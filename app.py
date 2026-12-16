"""ПР4: GUI загрузки, обучения и интерактивного исследования прогноза."""
from datetime import date
from pathlib import Path
import sys
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
from inflation_pas.data import load_csv, validate, collect, MACRO_COLUMNS, FULL_COLUMNS
from inflation_pas.service import run_analysis, export_zip

st.set_page_config(page_title='Прогноз инфляции • ПАС', page_icon='📈', layout='wide')
st.title('Прогноз месячной инфляции')
st.caption('Россия · горизонт один месяц · основная модель Ridge с USD/RUB, лагами инфляции и сезонностью')
with st.sidebar:
    st.header('Данные и расчет')
    source = st.radio('Источник', ['Контрольный набор', 'Загрузить CSV', 'Обновить из сети'])
    factors = st.selectbox('Факторы регрессии', ['Базовая: USD/RUB', 'USD/RUB + Brent + ключевая ставка', 'Полный набор: 7 внешних факторов'])
    include_full = factors == 'Полный набор: 7 внешних факторов'
    include_macro = factors != 'Базовая: USD/RUB'
    upload = st.file_uploader('CSV: date, cpi_mom и столбцы выбранных факторов', type=['csv']) if source == 'Загрузить CSV' else None
    months = st.selectbox('Месяцев для проверки', [12, 24, 36], index=2)
    first = st.number_input('Первый год', min_value=2010, max_value=date.today().year, value=2010) if source == 'Обновить из сети' else 2010
    if not include_macro:
        st.caption('Основной вариант: 11 признаков. ИПЦ: Audit-it; USD/RUB: Банк России.')
    else:
        st.caption('ИПЦ: Audit-it; валюты, ставка и М2: Банк России; Brent: EIA/FRED; ИЦП и безработица: IMF IFS через DBnomics.')
    if include_full:
        st.caption('Полный контрольный набор: 10.2013–09.2024. Новые месяцы ИЦП и безработицы не подставляются искусственно. Набор из трёх факторов сохранён по 09.2026.')
    clicked = st.button('Запустить анализ', type='primary')

if clicked:
    # При ошибке нового запуска старый результат не выдается за новый.
    st.session_state.pop('result', None)
    try:
        with st.spinner('Подготовка данных и временная проверка моделей…'):
            if source == 'Контрольный набор':
                dataset = 'monthly_full.csv' if include_full else ('monthly_macro.csv' if include_macro else 'monthly.csv')
                history = load_csv(ROOT / 'data/reference' / dataset)
            elif source == 'Загрузить CSV':
                if upload is None:
                    raise ValueError('Выберите CSV перед запуском анализа.')
                history = validate(pd.read_csv(upload))
            else:
                history = collect(int(first), date.today().year, ROOT / 'data/raw', include_macro=include_macro, include_full=include_full)
            if include_full and not set(FULL_COLUMNS).issubset(history.columns):
                raise ValueError('Для полного набора нужны usd_rub_mom, eur_rub_mom, brent_mom, key_rate, m2_mom, ppi_mom, unemployment_rate. Добавьте их в CSV или выберите другой набор факторов.')
            if include_macro and not set(MACRO_COLUMNS).issubset(history.columns):
                raise ValueError('Для трёх внешних факторов нужны usd_rub_mom, brent_mom и key_rate. Добавьте их в CSV или выберите базовую регрессию.')
            st.session_state.result = run_analysis(history, months, include_macro=include_macro, include_full=include_full)
            st.session_state.run_source = source
            st.session_state.run_factors = factors
        st.success('Расчет завершен')
    except (ValueError, KeyError, OSError, pd.errors.ParserError) as exc:
        st.error(f'Не удалось выполнить расчет: {exc}')
    except Exception as exc:
        st.error(f'Ошибка загрузки или расчета ({type(exc).__name__}): {exc}')

if 'result' not in st.session_state:
    st.info('Выберите источник слева и нажмите «Запустить анализ». Для первого запуска используйте контрольный набор.')
    st.markdown('**Формат CSV:** первое число месяца в `date`, месячный прирост в `cpi_mom` (например, `0.8`, а не `100.8`). Не менее 72 непрерывных месяцев без пропусков; для проверки на 36 месяцах — не менее 84.')
    if include_macro:
        st.caption('Три внешних фактора: usd_rub_mom и brent_mom — месячные изменения в %, key_rate — ставка на конец месяца в % годовых. Лаги инфляции и сезонность добавляются автоматически.')
    else:
        st.caption('Для основного варианта добавьте usd_rub_mom — месячное изменение курса USD/RUB в %. Лаги инфляции, курса и сезонность формируются автоматически.')
    if include_full:
        st.caption('Полный набор также включает eur_rub_mom, m2_mom, ppi_mom (месячные изменения в %) и unemployment_rate (уровень безработицы в %). М2, ИЦП и безработица сдвигаются минимум на два месяца относительно целевого месяца.')
    st.stop()

r = st.session_state.result
history = r['history']
st.caption(f"Результат запуска: {st.session_state.run_source} · {len(history)} наблюдение(й) · последний факт {history.index[-1]:%m.%Y}. Изменения настроек применяются после нового запуска.")
st.caption(f"Факторы выполненного расчёта: {st.session_state.run_factors}. Число признаков: {len(r['features'])}. Все наблюдаемые факторы используются с лагами.")
future = pd.Timestamp(r['forecasts'].date.iloc[0])
if future.to_period('M') < pd.Timestamp.today().to_period('M'):
    st.warning(f'Прогноз на {future:%m.%Y} — исторический пример: исходные данные заканчиваются {history.index[-1]:%m.%Y}.')
model = st.selectbox('Модель для просмотра', ['ridge', 'linear', 'seasonal'])
metric = r['metrics'].set_index('model').loc[model]
a,b,c = st.columns(3)
a.metric('MAE, п.п.', f'{metric.MAE:.3f}')
b.metric('RMSE, п.п.', f'{metric.RMSE:.3f}')
c.metric('MASE', f'{metric.MASE:.3f}')
st.caption('Карточки рассчитаны на всем проверочном периоде. Фильтр ниже изменяет только графики и таблицу ошибок.')
forecast_tab, compare_tab, data_tab, bi_tab = st.tabs(['Прогноз и ошибки', 'Сравнение моделей', 'Данные и коэффициенты', 'Power BI и экспорт'])
with forecast_tab:
    g = r['backtest'].query('model == @model').copy()
    bounds = st.slider('Проверочный период', 0, len(g)-1, (0,len(g)-1), format='%d')
    g = g.iloc[bounds[0]:bounds[1]+1]
    st.caption(f'Отображаются месяцы {g.date.min():%m.%Y} — {g.date.max():%m.%Y}')
    fig=go.Figure()
    fig.add_scatter(x=g.date,y=g.upper_95,name='Верхняя граница 95%',line={'width':0})
    fig.add_scatter(x=g.date,y=g.lower_95,name='95% интервал',fill='tonexty',line={'width':0})
    fig.add_scatter(x=g.date,y=g.actual,name='Факт',line={'color':'#222222'})
    fig.add_scatter(x=g.date,y=g.prediction,name='Прогноз',line={'color':'#d47724'})
    fig.update_layout(yaxis_title='Инфляция, % м/м',xaxis_title='Месяц')
    st.plotly_chart(fig, width='stretch')
    st.plotly_chart(px.bar(g.assign(error=g.actual-g.prediction),x='date',y='error',labels={'date':'Месяц','error':'Факт − прогноз, п.п.'}),width='stretch')
    st.dataframe(g, hide_index=True)
    st.subheader(f'Следующий месяц после последнего факта: {future:%m.%Y}')
    st.dataframe(r['forecasts'], hide_index=True)
    st.caption('Итоговый прогноз строится для linear и ridge; seasonal используется как ориентир в бэктесте. Интервалы эмпирические; покрытие может быть ниже номинального.')
with compare_tab:
    st.dataframe(r['metrics'], hide_index=True)
    st.plotly_chart(px.bar(r['metrics'].melt(id_vars='model',value_vars=['MAE','RMSE']),x='model',y='value',color='variable',barmode='group',labels={'value':'Ошибка, п.п.'}),width='stretch')
    st.caption('Покрытие интервалов считается только на месяцах, для которых накоплено не менее 12 прошлых ошибок; см. n_interval. Все модели оценены на одинаковом периоде.')
with data_tab:
    st.dataframe(history)
    st.plotly_chart(px.line(history,x=history.index,y='cpi_mom',labels={'cpi_mom':'Инфляция, % м/м','date':'Месяц'}),width='stretch')
    st.plotly_chart(px.bar(r['coefficients'],x='coefficient_standardized',y='feature',color='model',barmode='group'),width='stretch')
    st.caption('Коэффициенты стандартизованных признаков отражают условные связи, а не причинные эффекты. Бэктест использует актуальный снимок истории без восстановления дат публикаций и пересмотров.')
with bi_tab:
    st.download_button('Скачать данные для Power BI (ZIP)', export_zip(r),file_name='inflation_powerbi.zip',mime='application/zip')
    st.markdown('1. Распакуйте ZIP в постоянную папку.\n2. В Power BI создайте текстовый параметр `DataFolder` с путем к ней.\n3. Добавьте запросы из `bi/power_query/` и меры из `bi/measures.dax`.\n4. Настройте связи и визуализации по `bi/README.md`. После нового расчета замените CSV и нажмите «Обновить» в Power BI.')
    st.info('Экспорт готов к подключению. Файл PBIX собирается и проверяется в Power BI Desktop отдельно; этот интерфейс не запускает Desktop.')
