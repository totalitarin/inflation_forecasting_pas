"""М2, EUR/RUB, ИЦП и безработица: загрузка и согласование месячных наблюдений."""
from io import BytesIO
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from .data import download, validate

M2_URL = 'https://www.cbr.ru/vfs/statistics/credit_statistics/monetary_agg.xlsx'
IFS_ROOT = 'https://api.db.nomics.world/v22/series/IMF/IFS/'
PPI_SERIES = 'M.RU.PPPI_IX'
UNEMPLOYMENT_SERIES = 'M.RU.LUR_PT'


def parse_m2_xlsx(body):
    """М2 на 1-е число = остаток на конец предыдущего месяца, млрд руб."""
    table = pd.read_excel(BytesIO(body), sheet_name='Денежные агрегаты', header=None)
    labels = table.iloc[:, 0].astype(str).str.strip()
    matches = table.loc[labels.eq('Денежный агрегат М2')]
    if len(matches) != 1:
        raise ValueError('Не найдена единственная строка денежного агрегата М2')
    dates = pd.to_datetime(table.iloc[0, 1:], errors='raise')
    values = pd.to_numeric(matches.iloc[0, 1:], errors='raise')
    frame = pd.DataFrame({'date': dates.to_numpy(), 'm2_bn': values.to_numpy()})
    if frame.date.duplicated().any() or not frame.date.dt.is_month_start.all():
        raise ValueError('Некорректные отчётные даты М2')
    if not np.isfinite(frame.m2_bn).all() or (frame.m2_bn <= 0).any():
        raise ValueError('Некорректные значения М2')
    frame['date'] = frame.date - pd.offsets.MonthBegin(1)
    frame = frame.sort_values('date').set_index('date').asfreq('MS')
    frame['m2_mom'] = frame.m2_bn.pct_change(fill_method=None) * 100
    return frame


def parse_ifs_json(text, series_code, column):
    """Точная месячная серия IMF IFS через зеркало DBnomics, без интерполяции."""
    payload = json.loads(text)
    docs = payload.get('series', {}).get('docs', [])
    if len(docs) != 1:
        raise ValueError(f'Ожидается одна серия IFS: {series_code}')
    series = docs[0]
    dimensions = series.get('dimensions', {})
    if (series.get('series_code') != series_code or dimensions.get('REF_AREA') != 'RU'
            or dimensions.get('FREQ') != 'M'):
        raise ValueError(f'Неверная страна, частота или код IFS: {series_code}')
    dates = pd.PeriodIndex(series['period'], freq='M').to_timestamp()
    values = pd.to_numeric(pd.Series(series['value']), errors='raise')
    if len(dates) != len(values) or dates.has_duplicates or not np.isfinite(values).all():
        raise ValueError(f'Некорректные наблюдения IFS: {series_code}')
    frame = pd.DataFrame({column: values.to_numpy()}, index=dates.rename('date')).sort_index().asfreq('MS')
    if frame.isna().any().any():
        raise ValueError(f'Пропущенные месяцы IFS: {series_code}')
    return frame


def parse_currency_xml(body, column='eur_rub'):
    """Официальный дневной курс на единицу валюты -> среднее месяца -> прирост, %."""
    records = []
    for row in ET.fromstring(body).findall('Record'):
        value = float(row.findtext('Value').replace(',', '.'))
        nominal = float(row.findtext('Nominal').replace(',', '.'))
        if nominal <= 0 or value <= 0:
            raise ValueError('Некорректный курс или номинал валюты')
        records.append((pd.to_datetime(row.attrib['Date'], format='%d.%m.%Y'), value / nominal))
    if not records:
        raise ValueError('Пустой ответ Банка России по валюте')
    daily = pd.DataFrame(records, columns=['date', column]).set_index('date').sort_index()
    if daily.index.has_duplicates:
        raise ValueError('Повторяющиеся даты валютного курса')
    monthly = daily.resample('MS').mean()
    monthly[column + '_mom'] = monthly[column].pct_change(fill_method=None) * 100
    return monthly


def add_full_data(history, raw_dir):
    """Пересечение реальных рядов; окончания источников не продлеваются вперёд."""
    raw_dir = Path(raw_dir)
    start = history.index[0] - pd.DateOffset(years=1)
    end = history.index[-1] + pd.offsets.MonthEnd()
    eur_url = ('https://www.cbr.ru/scripts/XML_dynamic.asp?'
               f'date_req1={start:%d/%m/%Y}&date_req2={end:%d/%m/%Y}&VAL_NM_RQ=R01239')
    sources = {'m2.xlsx': M2_URL, 'eur.xml': eur_url,
               'ppi_ifs.json': IFS_ROOT + PPI_SERIES + '?observations=1',
               'unemployment_ifs.json': IFS_ROOT + UNEMPLOYMENT_SERIES + '?observations=1'}
    bodies = {name: download(url, raw_dir / name, raw_dir / 'downloads.jsonl')
              for name, url in sources.items()}
    m2 = parse_m2_xlsx(bodies['m2.xlsx'])
    eur = parse_currency_xml(bodies['eur.xml'])
    ppi = parse_ifs_json(bodies['ppi_ifs.json'].decode('utf-8'), PPI_SERIES, 'ppi_index')
    if (ppi.ppi_index <= 0).any():
        raise ValueError('Индекс цен производителей должен быть положительным')
    ppi['ppi_mom'] = ppi.ppi_index.pct_change(fill_method=None) * 100
    unemployment = parse_ifs_json(bodies['unemployment_ifs.json'].decode('utf-8'),
                                  UNEMPLOYMENT_SERIES, 'unemployment_rate')
    if not unemployment.unemployment_rate.between(0, 100).all():
        raise ValueError('Уровень безработицы должен быть в процентах от 0 до 100')
    inputs = [m2, eur, ppi, unemployment]
    last_complete = pd.Timestamp.now().to_period('M').to_timestamp() - pd.offsets.MonthBegin()
    left = max([history.index[0]] + [f.dropna().index.min() for f in inputs])
    right = min([history.index[-1], last_complete] + [f.dropna().index.max() for f in inputs])
    if left > right:
        raise ValueError('Нет общего периода для полного набора факторов')
    merged = history.copy()
    for frame in inputs:
        merged = merged.drop(columns=frame.columns, errors='ignore').join(frame)
    # validate останавливает расчёт при внутренних пропусках, вместо удаления месяцев.
    return validate(merged.loc[left:right].reset_index())
