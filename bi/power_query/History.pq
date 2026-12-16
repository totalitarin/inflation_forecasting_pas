let
    Source = Csv.Document(File.Contents(DataFolder & "\History.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    NumericColumns = List.Intersect({Table.ColumnNames(Headers), {"cpi_mom", "usd_rub_mom", "brent_usd", "brent_mom", "key_rate"}}),
    Types = {{"date", type date}} & List.Transform(NumericColumns, each {_, type number}),
    Typed = Table.TransformColumnTypes(Headers, Types, "en-US")
in
    Typed
