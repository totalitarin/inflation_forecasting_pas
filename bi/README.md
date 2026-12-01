# Подключение Power BI Desktop

В Streamlit выполните расчет и скачайте ZIP на вкладке «Power BI и экспорт». Распакуйте его в постоянную папку, например C:\InflationData. Путь репозитория не требуется.

## Подключение

1. «Преобразовать данные» → «Управление параметрами» → создайте текстовый DataFolder = C:\InflationData (без завершающего слеша).
2. Создайте семь пустых запросов: History, Backtest, Forecast, Metrics, Coefficients, Calendar, Models. Для каждого откройте расширенный редактор и вставьте соответствующий файл из power_query. Запросы используют UTF-8, запятую и en-US для чисел с точкой независимо от региональных настроек Windows.
3. «Закрыть и применить». В модели создайте связи 1:* с односторонней фильтрацией: Calendar[date] → History[date], Backtest[date], Forecast[date]; Models[model] → Backtest[model], Forecast[model], Metrics[model], Coefficients[model]. Не связывайте фактовые таблицы между собой.
4. Каждую меру из measures.dax создайте отдельно. Для Coverage95 задайте формат процентов; для инфляции и ошибок — десятичное число, НЕ формат процентов: 0.8 уже означает 0,8% м/м.

## Страницы отчета

«Динамика»: срез Models[name] с единственным выбором, срез Calendar[date], карточки MAE/RMSE/MASE, линейный график Calendar[date] + меры Actual/Prediction. Нижнюю и верхнюю границы можно добавить как линии Lower95/Upper95. Карточки пересчитываются для выбранных месяцев, в отличие от полной сводки Metrics.

«Ошибки»: столбцы Calendar[date] и Bias, таблица Backtest с фактом, прогнозом и ошибкой; карточки Coverage95 и Observations. Coverage95 исключает первые месяцы без интервалов, а не считает их промахами.

«Модели»: матрица Models[name] × MAE/RMSE/MASE, диаграммы сравнения. Forecast — отдельная таблица следующего месяца, два прогноза; при выборе seasonal она будет пустой, поскольку seasonal применяется только в бэктесте.

«Факторы»: Coefficients[feature], Coefficients[coefficient_standardized] и Models[name]. Коэффициенты не причинные эффекты.

Сохраните отчет как Inflation.pbix. Для обновления замените все CSV новым экспортом и нажмите «Обновить». Облачная публикация не требуется. При смене папки измените DataFolder.

## Статус проверки

Python-экспорт проверен автоматическими тестами. Power Query и DAX подготовлены для сборки в Desktop; выполнение M/DAX и внешний вид PBIX в данной среде не проверены. Готового PBIX в репозитории нет.

Документация: https://learn.microsoft.com/powerquery-m/csv-document ; https://learn.microsoft.com/powerquery-m/table-transformcolumntypes
