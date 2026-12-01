"""Vocabulary backed by wordfreq plus chess terms (implements ports.Vocabulary).

wordfreq gives a Zipf frequency (0 to about 8) for a word in general English. Indian first names
score about 2.4 to 3.4, close to chess words such as 'rook' (3.1) or 'checkmate' (3.0), so the
threshold is set above that (default 3.5) and chess words are kept through an explicit list.
"""

from __future__ import annotations

from functools import lru_cache

from wordfreq import zipf_frequency

CHESS_TERMS = frozenset({
    # pieces, board, rules
    "chess", "chessboard", "king", "queen", "rook", "rooks", "bishop", "bishops", "knight", "knights",
    "pawn", "pawns", "piece", "pieces", "board", "square", "squares", "rank", "ranks", "file", "files",
    "diagonal", "diagonals", "check", "checkmate", "checkmates", "mate", "stalemate", "castle",
    "castling", "castled", "promotion", "promote", "en", "passant", "capture", "captures", "notation",
    "kingside", "queenside", "white", "black", "move", "moves",
    # phases and plans
    "opening", "openings", "middlegame", "endgame", "endgames", "tempo", "development", "centre",
    "center", "opposition", "zugzwang", "fianchetto", "gambit", "gambits", "blunder", "blunders",
    "draw", "resign", "resigns", "tournament", "rating", "puzzle", "puzzles", "lichess",
    # tactics
    "fork", "forks", "pin", "pins", "pinned", "skewer", "skewers", "deflection", "decoy",
    "discovered", "discovery", "sacrifice", "sacrifices", "interference", "overloading", "overload",
    "zwischenzug", "outpost", "battery", "smothered", "perpetual", "backrank",
    # common openings (several are surnames, but they are chess vocabulary here)
    "sicilian", "dragon", "najdorf", "french", "caro", "kann", "ruy", "lopez", "italian", "giuoco",
    "scandinavian", "english", "dutch", "slav", "grunfeld", "nimzo", "indian", "london", "catalan",
    "pirc", "alekhine", "philidor", "petrov", "scotch", "vienna", "evans", "benoni", "budapest",
})


class WordfreqVocabulary:
    def __init__(self, min_zipf: float = 3.5) -> None:
        self._min_zipf = min_zipf

    def is_common(self, word: str) -> bool:
        return _is_common(word.lower(), self._min_zipf)


@lru_cache(maxsize=50_000)
def _is_common(word: str, min_zipf: float) -> bool:
    return word in CHESS_TERMS or zipf_frequency(word, "en") >= min_zipf
