let
    Source = Csv.Document(File.Contents(DataFolder & "\History.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"cpi_mom", type number}}, "en-US")
in
    Typed
