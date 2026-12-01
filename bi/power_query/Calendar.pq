let
    Source = Csv.Document(File.Contents(DataFolder & "\Calendar.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"date", type date}, {"year", type number}, {"month", type number}}, "en-US")
in
    Typed
