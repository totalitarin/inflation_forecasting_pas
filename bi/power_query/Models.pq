let
    Source = Csv.Document(File.Contents(DataFolder & "\Models.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {}, "en-US")
in
    Typed
