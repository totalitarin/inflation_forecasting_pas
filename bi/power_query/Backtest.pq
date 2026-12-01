let
    Source = Csv.Document(File.Contents(DataFolder & "\Backtest.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"actual", type number}, {"prediction", type number}, {"mase_scale", type number}, {"lower_80", type number}, {"upper_80", type number}, {"lower_95", type number}, {"upper_95", type number}, {"error", type number}, {"absolute_error", type number}, {"squared_error", type number}, {"scaled_error", type number}}, "en-US")
in
    Typed
