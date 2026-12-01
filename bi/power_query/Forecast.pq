let
    Source = Csv.Document(File.Contents(DataFolder & "\Forecast.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"prediction", type number}, {"alpha", type number}, {"inner_cv_MAE", type number}, {"lower_80", type number}, {"upper_80", type number}, {"lower_95", type number}, {"upper_95", type number}}, "en-US")
in
    Typed
