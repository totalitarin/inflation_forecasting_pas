let
    Source = Csv.Document(File.Contents(DataFolder & "\Coefficients.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"coefficient_standardized", type number}}, "en-US")
in
    Typed
