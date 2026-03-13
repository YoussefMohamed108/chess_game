from flask import Flask, request, jsonify, send_from_directory
import chess
from ai import best_move

app = Flask(__name__)
board = chess.Board()


def board_state():
    """Return everything the frontend needs to render the position."""
    legal = [m.uci() for m in board.legal_moves]
    return {
        "fen": board.fen(),
        "legal_moves": legal,
        "in_check": board.is_check(),
        "game_over": board.is_game_over(),
        "result": _result_text(board) if board.is_game_over() else None,
    }


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


@app.route("/state", methods=["GET"])
def state():
    return jsonify(board_state())


@app.route("/reset", methods=["POST"])
def reset():
    global board
    board = chess.Board()
    return jsonify(board_state())


@app.route("/move", methods=["POST"])
def move():
    global board

    data = request.json
    user_move = data.get("move", "")

    try:
        m = chess.Move.from_uci(user_move)
    except Exception:
        return jsonify({"error": "Invalid move format"})

    if m not in board.legal_moves:
        return jsonify({"error": "Illegal move"})

    board.push(m)

    if board.is_game_over():
        return jsonify({**board_state(), "user_move": user_move, "ai_move": None})

    ai_m = best_move(board)
    board.push(ai_m)

    return jsonify({**board_state(), "user_move": user_move, "ai_move": ai_m.uci()})


def _result_text(b):
    if b.is_checkmate():
        winner = "Black" if b.turn == chess.WHITE else "White"
        return f"Checkmate — {winner} wins!"
    if b.is_stalemate():             return "Stalemate — Draw"
    if b.is_insufficient_material(): return "Insufficient material — Draw"
    if b.is_seventyfive_moves():     return "75-move rule — Draw"
    if b.is_fivefold_repetition():   return "Fivefold repetition — Draw"
    return "Game Over"


if __name__ == "__main__":
    app.run(debug=True)
