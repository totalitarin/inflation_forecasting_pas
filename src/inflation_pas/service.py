"""Общий сценарий расчета и переносимый экспорт для GUI и Power BI."""
from io import BytesIO
import json
from zipfile import ZipFile, ZIP_DEFLATED
import pandas as pd
from .data import make_features
from .analysis import evaluate, forecast


def run_analysis(history, months=36, include_macro=False, include_full=False):
    x, y, future = make_features(history, include_macro=include_macro, include_full=include_full)
    backtest, metrics = evaluate(x, y, history.cpi_mom, months)
    forecasts, coefficients = forecast(x, y, future, backtest)
    return {'history': history, 'backtest': backtest, 'metrics': metrics,
            'forecasts': pd.DataFrame(forecasts), 'coefficients': coefficients,
            'features': list(x.columns)}


def export_tables(result):
    """Одна строка backtest — один месяц одной модели; проценты не доли."""
    backtest = result['backtest'].copy()
    backtest['error'] = backtest.actual - backtest.prediction
    backtest['absolute_error'] = backtest.error.abs()
    backtest['squared_error'] = backtest.error ** 2
    backtest['scaled_error'] = backtest.absolute_error.div(backtest.mase_scale.replace(0, float('nan')))
    tables = {'History': result['history'].reset_index(), 'Backtest': backtest,
              'Forecast': result['forecasts'], 'Metrics': result['metrics'],
              'Coefficients': result['coefficients']}
    dates = pd.to_datetime(pd.concat([tables['History'].date, tables['Forecast'].date])).drop_duplicates().sort_values()
    tables['Calendar'] = pd.DataFrame({'date': dates})
    tables['Calendar']['year'] = dates.dt.year.to_numpy()
    tables['Calendar']['month'] = dates.dt.month.to_numpy()
    tables['Models'] = pd.DataFrame({'model': ['linear', 'ridge', 'seasonal'],
                                   'name': ['Линейная регрессия', 'Ridge', 'Сезонный прогноз']})
    return tables


def export_zip(result):
    stream = BytesIO()
    with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
        for name, table in export_tables(result).items():
            archive.writestr(f'{name}.csv', table.to_csv(index=False, date_format='%Y-%m-%d'))
        archive.writestr('metadata.json', json.dumps({
            'last_observation': str(result['history'].index[-1].date()),
            'test_months': int(result['metrics'].n_test.iloc[0]),
            'features': result.get('features', []),
            'units': 'Inflation and errors: percent / percentage points, not fractions',
            'limitation': 'Retrospective latest-vintage backtest; empirical intervals'}, indent=2))
    return stream.getvalue()
