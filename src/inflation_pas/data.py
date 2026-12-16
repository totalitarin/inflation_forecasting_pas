"""Загрузка, проверка и формирование признаков без будущих наблюдений."""
from io import StringIO
from pathlib import Path
import json
import time
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

MONTHS = 'январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь'.split()
MACRO_COLUMNS = ('usd_rub_mom', 'brent_mom', 'key_rate')
FULL_COLUMNS = MACRO_COLUMNS + ('eur_rub_mom', 'm2_mom', 'ppi_mom', 'unemployment_rate')


def download(url, path, log_path):
    """Сохраняет ответ и журнал; повторяет временно неуспешные запросы."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {'url': url, 'downloaded_at': pd.Timestamp.now(tz='UTC').isoformat()}
    try:
        for attempt in range(3):
            try:
                # FRED отклоняет часть нестандартных User-Agent; стандартный urllib работает и без ключа API.
                with urlopen(Request(url), timeout=30) as response:
                    body = response.read()
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
        path.write_bytes(body)
        event.update(status='ok', bytes=len(body), path=str(path))
        return body
    except Exception as exc:
        event.update(status='error', error=str(exc))
        raise
    finally:
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + '\n')


def parse_cpi_html(text):
    """Таблица Audit-it: ИПЦ к предыдущему месяцу, 100,xx -> 0,xx %."""
    records = []
    for table in pd.read_html(StringIO(text), decimal=',', thousands=None):
        for column in table.columns[1:]:
            try:
                year = int(str(column))
            except ValueError:
                continue
            for _, row in table.iterrows():
                month = str(row.iloc[0]).strip().lower()
                if month not in MONTHS:
                    continue
                value = pd.to_numeric(str(row[column]).replace(',', '.'), errors='coerce')
                if pd.notna(value):
                    records.append({'date': f'{year}-{MONTHS.index(month)+1:02d}-01', 'cpi_mom': value - 100})
    if not records:
        raise ValueError('Таблица месячного ИПЦ не распознана')
    return pd.DataFrame(records)


def parse_brent_csv(text):
    """FRED/EIA DCOILBRENTEU: средняя цена за месяц и её прирост, %."""
    daily = pd.read_csv(StringIO(text), na_values=['.'])
    if not {'observation_date', 'DCOILBRENTEU'}.issubset(daily.columns):
        raise ValueError('Не распознан CSV Brent из FRED')
    daily['date'] = pd.to_datetime(daily.observation_date, errors='raise')
    daily['brent_usd'] = pd.to_numeric(daily.DCOILBRENTEU, errors='raise')
    daily = daily.dropna(subset=['brent_usd']).sort_values('date')
    if daily.empty or daily.date.duplicated().any() or (daily.brent_usd <= 0).any():
        raise ValueError('Пустой или некорректный ряд Brent')
    monthly = daily.set_index('date')[['brent_usd']].resample('MS').mean()
    monthly['brent_mom'] = monthly.brent_usd.pct_change(fill_method=None) * 100
    return monthly


def parse_key_rate_html(text):
    """Банк России: ставка на конец месяца, % годовых; до 09.2013 не заполняется."""
    for table in pd.read_html(StringIO(text), decimal=',', thousands=None):
        if len(table.columns) < 2:
            continue
        dates = pd.to_datetime(table.iloc[:, 0], format='%d.%m.%Y', errors='coerce')
        values = pd.to_numeric(table.iloc[:, 1].astype(str).str.replace(',', '.'), errors='coerce')
        valid = dates.notna() & values.notna()
        if not valid.any():
            continue
        daily = pd.DataFrame({'date': dates[valid], 'key_rate': values[valid]})
        if daily.date.duplicated().any() or (daily.key_rate < 0).any():
            raise ValueError('Некорректная история ключевой ставки')
        return daily.sort_values('date').set_index('date').resample('MS').last()
    raise ValueError('Таблица ключевой ставки Банка России не распознана')


def add_macro_data(history, raw_dir):
    """Добавляет Brent и ставку; обрезает только края общего опубликованного периода."""
    raw_dir = Path(raw_dir)
    end = history.index[-1] + pd.offsets.MonthEnd()
    key_url = ('https://www.cbr.ru/hd_base/KeyRate/?UniDbQuery.Posted=True'
               f'&UniDbQuery.From=17.09.2013&UniDbQuery.To={end:%d.%m.%Y}')
    brent_url = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU'
    brent_body = download(brent_url, raw_dir / 'brent.csv', raw_dir / 'downloads.jsonl')
    key_body = download(key_url, raw_dir / 'key_rate.html', raw_dir / 'downloads.jsonl')
    brent = parse_brent_csv(brent_body.decode('utf-8-sig'))
    key = parse_key_rate_html(key_body.decode('utf-8-sig'))
    # Текущий незаконченный месяц не считается полным наблюдением.
    last_complete = pd.Timestamp.now().to_period('M').to_timestamp() - pd.offsets.MonthBegin()
    brent = brent.loc[:last_complete]
    key = key.loc[:last_complete]
    # В сентябре 2013 ставка введена посреди месяца: начинаем с октября.
    start = max(history.index[0], pd.Timestamp('2013-10-01'), brent.brent_mom.first_valid_index())
    stop = min(history.index[-1], brent.brent_mom.last_valid_index(), key.key_rate.last_valid_index())
    merged = history.drop(columns=['brent_usd', 'brent_mom', 'key_rate'], errors='ignore').join(brent).join(key)
    merged = merged.loc[start:stop]
    if merged.empty:
        raise ValueError('Нет общего периода для инфляции, Brent и ключевой ставки')
    # Пропуски внутри истории не интерполируются и не удаляются молча.
    return validate(merged.reset_index())


def collect(start_year, end_year, raw_dir, include_macro=False, include_full=False):
    """ИПЦ из вторичной публикации Росстата и USD/RUB из XML Банка России."""
    raw_dir = Path(raw_dir)
    frames = []
    # На каждой странице пять лет; первая страница содержит текущий год.
    current = pd.Timestamp.now().year
    for interval in range(1, (current - start_year) // 5 + 2):
        url = 'https://www.audit-it.ru/inform/inflation/'
        if interval > 1:
            url += f'?years_interval={interval}'
        body = download(url, raw_dir / f'cpi_{interval}.html', raw_dir / 'downloads.jsonl')
        frames.append(parse_cpi_html(body.decode('utf-8')))
    cpi = pd.concat(frames).drop_duplicates()
    cpi['date'] = pd.to_datetime(cpi['date'])
    cpi = cpi[cpi.date.dt.year.between(start_year, end_year)]
    rates = []
    for year in range(start_year - 1, end_year + 1):
        url = ('https://www.cbr.ru/scripts/XML_dynamic.asp?'
               f'date_req1=01/01/{year}&date_req2=31/12/{year}&VAL_NM_RQ=R01235')
        body = download(url, raw_dir / f'usd_{year}.xml', raw_dir / 'downloads.jsonl')
        for record in ET.fromstring(body).findall('Record'):
            value = float(record.findtext('Value').replace(',', '.'))
            nominal = float(record.findtext('Nominal').replace(',', '.'))
            rates.append((pd.to_datetime(record.attrib['Date'], dayfirst=True), value / nominal))
    if not rates:
        raise ValueError('Банк России вернул пустой ряд USD/RUB')
    usd = pd.DataFrame(rates, columns=['date', 'usd_rub']).drop_duplicates('date').set_index('date')
    usd = usd.resample('MS').mean()
    usd['usd_rub_mom'] = usd.usd_rub.pct_change(fill_method=None) * 100
    history = validate(cpi.merge(usd[['usd_rub_mom']], on='date', how='left'))
    if include_macro or include_full:
        history = add_macro_data(history, raw_dir)
    if include_full:
        from .full_data import add_full_data
        history = add_full_data(history, raw_dir)
    return history


def validate(frame):
    frame = frame.copy()
    required = {'date', 'cpi_mom'}
    if not required.issubset(frame.columns):
        raise ValueError('Нужны столбцы date и cpi_mom (прирост в %, не индекс 100+)')
    dates = pd.to_datetime(frame.pop('date'), errors='raise')
    if not dates.dt.is_month_start.all():
        raise ValueError('date должен обозначать первое число месяца')
    frame.index = pd.DatetimeIndex(dates, name='date')
    frame = frame.sort_index()
    if frame.index.has_duplicates:
        raise ValueError('Повторяющиеся месяцы')
    expected = pd.date_range(frame.index.min(), frame.index.max(), freq='MS')
    if not frame.index.equals(expected.rename('date')):
        raise ValueError('В месячном ряду есть пропуски')
    for col in frame:
        frame[col] = pd.to_numeric(frame[col], errors='raise')
    if not np.isfinite(frame.to_numpy()).all():
        raise ValueError('Пропущенные или бесконечные значения: исправьте исходную выгрузку')
    if not frame.cpi_mom.between(-20, 50).all():
        raise ValueError('Неправдоподобный cpi_mom: ожидается прирост, например 0.8, а не 100.8')
    if len(frame) < 72:
        raise ValueError('Нужно не менее 72 непрерывных месячных наблюдений')
    return frame


def load_csv(path):
    return validate(pd.read_csv(path))


def make_features(frame, include_macro=True, include_full=True):
    """Индекс строки — прогнозируемый месяц; все наблюдаемые признаки сдвинуты."""
    index = frame.index.append(pd.DatetimeIndex([frame.index[-1] + pd.offsets.MonthBegin()]))
    history = frame.reindex(index)
    x = pd.DataFrame(index=index)
    for lag in (1, 2, 3, 12):
        x[f'cpi_lag_{lag}'] = history.cpi_mom.shift(lag)
    for window in (3, 12):
        x[f'cpi_mean_{window}'] = history.cpi_mom.shift(1).rolling(window).mean()
    # Только явно поддержанные факторы: неизвестные колонки не становятся признаками.
    if 'usd_rub_mom' in history:
        for lag in (1, 2, 3):
            x[f'usd_change_lag_{lag}'] = history.usd_rub_mom.shift(lag)
    if include_macro:
        if 'brent_mom' in history:
            for lag in (1, 2, 3):
                x[f'brent_change_lag_{lag}'] = history.brent_mom.shift(lag)
        if 'key_rate' in history:
            for lag in (1, 3, 6):
                x[f'key_rate_lag_{lag}'] = history.key_rate.shift(lag)
        if include_full:
            factor_lags = {'eur_rub_mom': (1, 2, 3), 'm2_mom': (2, 3, 6),
                           'ppi_mom': (2, 3, 6), 'unemployment_rate': (2, 3, 6)}
            for factor, lags in factor_lags.items():
                if factor in history:
                    for lag in lags:
                        x[f'{factor}_lag_{lag}'] = history[factor].shift(lag)
    x['month_sin'] = np.sin(2 * np.pi * index.month / 12)
    x['month_cos'] = np.cos(2 * np.pi * index.month / 12)
    ready = x.dropna()
    train = ready.index.intersection(frame.index)
    return ready.loc[train], frame.loc[train, 'cpi_mom'], ready.iloc[[-1]]
