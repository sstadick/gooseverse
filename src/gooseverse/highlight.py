"""Highlight Goose declarations, literals and comments in the Zensical build."""

from pygments.lexer import RegexLexer, words
from pygments.token import Comment, Keyword, Name, Number, Operator, Punctuation, String, Text


class GooseLexer(RegexLexer):
    name = "Goose"
    aliases = ["goose"]
    filenames = ["*.goose"]
    tokens = {
        "root": [
            (r"\s+", Text.Whitespace),
            (r"//[^\n]*|/\*[\s\S]*?\*/", Comment),
            (r'"(?:\\.|[^"\\])*"', String.Double),
            (r"'(?:\\.|[^'\\])*'", String.Char),
            (words(("import", "from", "namespace", "struct", "enum", "type", "fn", "thread_fn",
                    "export", "simd", "inline", "deprecated", "recursive", "let", "var", "extern", "const", "pad",
                    "reusable", "checkfree", "if", "else", "while", "for", "in", "loop",
                    "block", "guard", "match", "defer", "return", "break", "continue",
                    "as", "self"), suffix=r"\b"), Keyword),
            (words(("true", "false", "null"), suffix=r"\b"), Keyword.Constant),
            (r"(?:[iu](?:8|16|32|64)|f(?:32|64)|bool|varint)\b", Keyword.Type),
            (r"0[xX][\da-fA-F_]+|0[bB][01_]+|\d[\d_]*(?:\.\d[\d_]*)?", Number),
            (r"[a-zA-Z_]\w*", Name),
            (r"[()\[\]{},;]", Punctuation),
            (r".", Operator),
        ]
    }
