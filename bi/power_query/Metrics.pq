let
    Source = Csv.Document(File.Contents(DataFolder & "\Metrics.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"MAE", type number}, {"RMSE", type number}, {"MASE", type number}, {"n_test", type number}, {"coverage_80", type number}, {"n_interval_80", type number}, {"coverage_95", type number}, {"n_interval_95", type number}}, "en-US")
in
    Typed
