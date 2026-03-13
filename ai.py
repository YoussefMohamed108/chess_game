import chess
import math

DEPTH = 3  # depth 3 + quiescence is faster AND stronger than broken depth 4

PIECE_VALUES = {
    chess.PAWN:   100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK:   500,
    chess.QUEEN:  900,
    chess.KING:   20000,
}

# PSTs: index 0=a8, 63=h1 (rank8→rank1). Positive = good square for that piece.
PAWN_PST = [
  0,  0,  0,  0,  0,  0,  0,  0,
 50, 50, 50, 50, 50, 50, 50, 50,
 10, 10, 20, 30, 30, 20, 10, 10,
  5,  5, 10, 25, 25, 10,  5,  5,
  0,  0,  0, 20, 20,  0,  0,  0,
  5, -5,-10,  0,  0,-10, -5,  5,
  5, 10, 10,-20,-20, 10, 10,  5,
  0,  0,  0,  0,  0,  0,  0,  0,
]
KNIGHT_PST = [
 -50,-40,-30,-30,-30,-30,-40,-50,
 -40,-20,  0,  0,  0,  0,-20,-40,
 -30,  0, 10, 15, 15, 10,  0,-30,
 -30,  5, 15, 20, 20, 15,  5,-30,
 -30,  0, 15, 20, 20, 15,  0,-30,
 -30,  5, 10, 15, 15, 10,  5,-30,
 -40,-20,  0,  5,  5,  0,-20,-40,
 -50,-40,-30,-30,-30,-30,-40,-50,
]
BISHOP_PST = [
 -20,-10,-10,-10,-10,-10,-10,-20,
 -10,  0,  0,  0,  0,  0,  0,-10,
 -10,  0,  5, 10, 10,  5,  0,-10,
 -10,  5,  5, 10, 10,  5,  5,-10,
 -10,  0, 10, 10, 10, 10,  0,-10,
 -10, 10, 10, 10, 10, 10, 10,-10,
 -10,  5,  0,  0,  0,  0,  5,-10,
 -20,-10,-10,-10,-10,-10,-10,-20,
]
ROOK_PST = [
  0,  0,  0,  0,  0,  0,  0,  0,
  5, 10, 10, 10, 10, 10, 10,  5,
 -5,  0,  0,  0,  0,  0,  0, -5,
 -5,  0,  0,  0,  0,  0,  0, -5,
 -5,  0,  0,  0,  0,  0,  0, -5,
 -5,  0,  0,  0,  0,  0,  0, -5,
 -5,  0,  0,  0,  0,  0,  0, -5,
  0,  0,  0,  5,  5,  0,  0,  0,
]
QUEEN_PST = [
 -20,-10,-10, -5, -5,-10,-10,-20,
 -10,  0,  0,  0,  0,  0,  0,-10,
 -10,  0,  5,  5,  5,  5,  0,-10,
  -5,  0,  5,  5,  5,  5,  0, -5,
   0,  0,  5,  5,  5,  5,  0, -5,
 -10,  5,  5,  5,  5,  5,  0,-10,
 -10,  0,  5,  0,  0,  0,  0,-10,
 -20,-10,-10, -5, -5,-10,-10,-20,
]
# King: NO positive values in middlegame — every square is a penalty
KING_MID_PST = [
 -80,-70,-70,-70,-70,-70,-70,-80,
 -60,-60,-60,-60,-60,-60,-60,-60,
 -40,-50,-50,-60,-60,-50,-50,-40,
 -30,-40,-40,-50,-50,-40,-40,-30,
 -20,-30,-30,-40,-40,-30,-30,-20,
 -10,-20,-20,-30,-30,-20,-20,-10,
  -5,-10,-10,-20,-20,-10,-10, -5,
  -5, -5,-10,-15,-15,-10, -5, -5,
]
KING_END_PST = [
 -20,-10,-10,-10,-10,-10,-10,-20,
 -10,  0,  0,  0,  0,  0,  0,-10,
 -10,  0, 10, 15, 15, 10,  0,-10,
 -10,  5, 15, 20, 20, 15,  5,-10,
 -10,  5, 15, 20, 20, 15,  5,-10,
 -10,  0, 10, 15, 15, 10,  0,-10,
 -10,  5,  5,  0,  0,  5,  5,-10,
 -20,-10,-10,-10,-10,-10,-10,-20,
]

PST = {
    chess.PAWN: PAWN_PST, chess.KNIGHT: KNIGHT_PST,
    chess.BISHOP: BISHOP_PST, chess.ROOK: ROOK_PST, chess.QUEEN: QUEEN_PST,
}


def _is_endgame(board):
    queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + \
             len(board.pieces(chess.QUEEN, chess.BLACK))
    minors = sum(len(board.pieces(pt, c))
                 for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK)
                 for c in (chess.WHITE, chess.BLACK))
    return queens == 0 or (queens == 2 and minors <= 2)


def _pst_val(pt, sq, color, endgame):
    if pt == chess.KING:
        tbl = KING_END_PST if endgame else KING_MID_PST
    else:
        tbl = PST[pt]
    idx = sq if color == chess.BLACK else chess.square_mirror(sq)
    return tbl[idx]


def _hanging_penalty(board):
    """
    Penalise pieces that are attacked by a lower-value piece and not defended,
    or attacked and the attacker has lower value.  Returns score from White's POV.
    """
    penalty = 0
    for color in (chess.WHITE, chess.BLACK):
        sign = 1 if color == chess.WHITE else -1
        for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            for sq in board.pieces(pt, color):
                attackers = board.attackers(not color, sq)
                if not attackers:
                    continue
                defenders = board.attackers(color, sq)
                # Find cheapest attacker
                min_attacker_val = min(
                    PIECE_VALUES[board.piece_at(a).piece_type]
                    for a in attackers
                )
                piece_val = PIECE_VALUES[pt]
                if not defenders:
                    # Completely undefended and attacked → hanging
                    penalty -= sign * piece_val // 2
                elif min_attacker_val < piece_val:
                    # Attacked by cheaper piece → likely losing exchange
                    penalty -= sign * (piece_val - min_attacker_val) // 3
    return penalty


def evaluate(board):
    # Terminal states
    if board.is_checkmate():
        # The side TO MOVE is in checkmate, so they lose
        return -29000 if board.turn == chess.WHITE else 29000
    if board.is_stalemate() or board.is_insufficient_material():
        return 0

    endgame = _is_endgame(board)
    score = 0

    # Material + PST
    for pt in PIECE_VALUES:
        for sq in board.pieces(pt, chess.WHITE):
            score += PIECE_VALUES[pt] + _pst_val(pt, sq, chess.WHITE, endgame)
        for sq in board.pieces(pt, chess.BLACK):
            score -= PIECE_VALUES[pt] + _pst_val(pt, sq, chess.BLACK, endgame)

    # Hanging pieces
    score += _hanging_penalty(board)

    # King safety
    if not endgame:
        w_has_ks = board.has_kingside_castling_rights(chess.WHITE)
        w_has_qs = board.has_queenside_castling_rights(chess.WHITE)
        b_has_ks = board.has_kingside_castling_rights(chess.BLACK)
        b_has_qs = board.has_queenside_castling_rights(chess.BLACK)

        # Reward keeping castling rights
        if w_has_ks: score += 40
        if w_has_qs: score += 25
        if b_has_ks: score -= 40
        if b_has_qs: score -= 25

        # Detect king that walked (lost both rights but not on castled square)
        wk = board.king(chess.WHITE)
        bk = board.king(chess.BLACK)
        w_lost_both = not w_has_ks and not w_has_qs
        b_lost_both = not b_has_ks and not b_has_qs
        if w_lost_both and wk not in (chess.G1, chess.C1, chess.E1):
            score -= 80   # walked king penalty
        if b_lost_both and bk not in (chess.G8, chess.C8, chess.E8):
            score += 80

    # Repetition penalty
    if board.is_repetition(2):
        score += 350 if board.turn == chess.BLACK else -350

    return score


# ── Move ordering ─────────────────────────────────────────────────────────────
def _move_priority(board, move):
    score = 0
    if board.is_castling(move):
        score += 2000
    if move.promotion:
        score += 1000 + PIECE_VALUES.get(move.promotion, 0)
    if board.is_capture(move):
        victim   = board.piece_at(move.to_square)
        attacker = board.piece_at(move.from_square)
        if victim and attacker:
            # MVV-LVA
            score += 1000 + 10 * PIECE_VALUES[victim.piece_type] \
                           - PIECE_VALUES[attacker.piece_type]
        else:
            score += 1000
    if board.gives_check(move):
        score += 500
    return score


# ── Negamax with alpha-beta (consistent sign convention) ─────────────────────
def _negamax(board, depth, alpha, beta):
    """
    Returns score from the perspective of the side to move.
    Positive = good for the side to move.
    """
    if board.is_game_over():
        if board.is_checkmate():
            return -29000  # current side is mated
        return 0           # draw

    if depth == 0:
        return _quiesce(board, alpha, beta)

    moves = sorted(board.legal_moves,
                   key=lambda m: _move_priority(board, m),
                   reverse=True)

    best = -math.inf
    for move in moves:
        board.push(move)
        val = -_negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        if val > best:
            best = val
        if val > alpha:
            alpha = val
        if alpha >= beta:
            break
    return best


def _quiesce(board, alpha, beta):
    """Only search captures until quiet. Consistent negamax sign."""
    stand_pat = _static_eval_for_side(board)
    if stand_pat >= beta:
        return beta
    if stand_pat > alpha:
        alpha = stand_pat

    for move in sorted(
        (m for m in board.legal_moves if board.is_capture(m)),
        key=lambda m: _move_priority(board, m),
        reverse=True
    ):
        board.push(move)
        val = -_quiesce(board, -beta, -alpha)
        board.pop()
        if val >= beta:
            return beta
        if val > alpha:
            alpha = val
    return alpha


def _static_eval_for_side(board):
    """evaluate() is from White's POV; convert to side-to-move POV."""
    raw = evaluate(board)
    return raw if board.turn == chess.WHITE else -raw


def best_move(board, depth=DEPTH):
    best_m   = None
    best_val = -math.inf
    alpha    = -math.inf
    beta     = math.inf

    moves = sorted(board.legal_moves,
                   key=lambda m: _move_priority(board, m),
                   reverse=True)

    for move in moves:
        board.push(move)
        val = -_negamax(board, depth - 1, -beta, -alpha)
        board.pop()
        if val > best_val:
            best_val = val
            best_m   = move
        if val > alpha:
            alpha = val

    return best_m

