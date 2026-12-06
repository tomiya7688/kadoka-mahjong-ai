"""MJAI の AI（MjaiBot）の対局の検証（ランダムな対局）。

審判（ここのテストの中の進行役）が、牌山から配牌とツモを作り、他家はランダムに打牌する。
bot（座席0）の応答は、審判が合法性を確かめてから適用する。
確かめる内容: 打牌・鳴き・槓・立直・和了が、手牌と状態の上で合法であること、
bot の手牌の枚数が審判の手牌と一致すること、和了が役と和了形の上で成り立つこと。
設計: docs/features/ai-serving-api.md（検証）
"""

import random

import pytest

from mahjong.hand import win_form, win_score
from mahjong.open_hand import MELD_ANKAN, MELD_CHI, MELD_KAN, MELD_PON
from mahjong.scoring import Context
from mahjong.tiles import kind_of_name
from mahjong.wall import build_wall, tile_kind
from mahjong_app.mjai_bot import MjaiBot, parse_tile, tile_name

BOT = 0
LEFT = 3
ROUNDS = 300


def _name_of_wall_tile(tile: int) -> str:
    # 牌山の番号（0〜36）から、MJAI の牌の名前（赤い5は 5mr など）
    return tile_name(tile_kind(tile), red=tile >= 34)


def _counts_of(names: list[str]) -> list[int]:
    counts = [0] * 34
    for name in names:
        counts[parse_tile(name)[0]] += 1
    return counts


def _valid_hora(hand: list[str], melds: list[tuple[str, int]], win: str, tsumo: bool, seed_ctx) -> bool:
    # 和了の形と役を、mahjong の判定で確かめる（審判の役の判定）
    counts = _counts_of(hand + [win])
    if not win_form(counts, melds):
        return False
    ctx = Context(tsumo=tsumo, dealer=seed_ctx["dealer"], round_wind=seed_ctx["round_wind"],
                  seat_wind=seed_ctx["seat_wind"])
    return win_score(counts, melds, parse_tile(win)[0], ctx) is not None


class Referee:
    # JSON-like comment
    # {
    #   "責務": { "Referee": "1局の進行役。他家の打牌を決め、bot の応答を合法性の上で適用する" },
    #   "フィールド": {
    #     "wall": "残りの牌山（MJAI の牌の名前の列）",
    #     "hands": "座席ごとの手牌（審判が持つ正しい手牌）",
    #     "melds": "座席0の副露（型と種類）",
    #     "bot": "検証する MjaiBot",
    #     "rng": "他家の打牌を選ぶ乱数"
    #   }
    # }
    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        tiles = [_name_of_wall_tile(tile) for tile in build_wall(seed)]
        self.dora_marker = tiles[0]
        self.wall = tiles[14:]
        self.hands = [[], [], [], []]
        for seat in range(4):
            self.hands[seat] = [self.wall.pop(0) for _ in range(13)]
        self.melds: list[tuple[str, int]] = []
        self.bot = MjaiBot()
        self.ctx = {"dealer": True, "round_wind": 0, "seat_wind": 0}
        self.finished = False

    def send(self, event: dict) -> dict:
        return self.bot.handle(event)

    def check_sync(self) -> None:
        # bot の手牌と審判の手牌の枚数が一致する（副露は除く）
        assert sum(self.bot.counts) == len(self.hands[BOT])

    def start(self) -> None:
        tehais = [list(hand) for hand in self.hands]
        tehais[BOT] = list(self.hands[BOT])
        for seat in (1, 2, 3):
            tehais[seat] = ["?"] * 13
        self.send({"type": "start_game", "id": BOT})
        self.send({"type": "start_kyoku", "bakaze": "E", "kyoku": 1, "honba": 0, "kyotaku": 0, "oya": 0,
                   "dora_marker": self.dora_marker, "scores": [25000] * 4, "tehais": tehais})
        self.check_sync()

    def draw_for(self, seat: int) -> str | None:
        if not self.wall:
            return None
        tile = self.wall.pop(0)
        self.hands[seat].append(tile)
        return tile

    def run(self) -> None:
        self.start()
        turn = 0
        while not self.finished:
            tile = self.draw_for(turn)
            if tile is None:
                return
            if turn == BOT:
                turn = self._bot_turn(tile, after_draw=True)
                continue
            # 他家のツモ（伏せた牌）。他家は、ランダムに打牌する
            self.send({"type": "tsumo", "actor": turn, "pai": "?"})
            discard = self.rng.choice(self.hands[turn])
            self.hands[turn].remove(discard)
            reply = self.send({"type": "dahai", "actor": turn, "pai": discard, "tsumogiri": False})
            if reply["type"] != "none":
                turn = self._bot_call(reply, turn, discard)
                continue
            turn = (turn + 1) % 4

    def _bot_turn(self, tile: str, after_draw: bool) -> int:
        # bot の手番: ツモに応答し、必要なら槓・立直を経て打牌する
        reply = self.send({"type": "tsumo", "actor": BOT, "pai": tile})
        return self._apply_bot_action(reply, drawn=tile)

    def _apply_bot_action(self, reply: dict, drawn: str) -> int:
        kind_type = reply["type"]
        if kind_type == "hora":
            assert reply["target"] == BOT
            assert _valid_hora(self._hand_without(drawn), self.melds, drawn, True, self.ctx)
            self.finished = True
            return BOT
        if kind_type == "dahai":
            return self._apply_discard(reply, drawn)
        if kind_type == "reach":
            # 立直の宣言。サーバーの通知（reach）に、打牌で応える
            reply = self.send({"type": "reach", "actor": BOT})
            return self._apply_discard(reply, drawn)
        if kind_type == "kakan":
            # 加槓: ポンの副露に、手牌の4枚目を加える
            pai = reply["pai"]
            self._remove_any(pai)
            for name in reply["consumed"]:
                assert parse_tile(name)[0] == parse_tile(pai)[0]
            kind = parse_tile(pai)[0]
            assert (MELD_PON, kind) in self.melds, "加槓は、ポンの副露があるときだけ"
            self.melds[self.melds.index((MELD_PON, kind))] = (MELD_KAN, kind)
            self.send(dict(reply))
            tile = self.draw_for(BOT)
            return self._bot_turn(tile, after_draw=False) if tile else BOT
        if kind_type == "ankan":
            assert len(reply["consumed"]) == 4
            for name in reply["consumed"]:
                self._remove_any(name)
            self.melds.append((MELD_ANKAN, parse_tile(reply["consumed"][0])[0]))
            self.send(dict(reply, type="ankan"))
            # 嶺上牌（ツモ）
            tile = self.draw_for(BOT)
            return self._bot_turn(tile, after_draw=False) if tile else BOT
        raise AssertionError(f"bot の手番の応答が不正です: {reply}")

    def _remove_any(self, name: str) -> None:
        # 同じ名前（赤い5の区別を含む）を優先して取り除く。なければ同じ種類を取り除く
        if name in self.hands[BOT]:
            self.hands[BOT].remove(name)
            return
        kind = parse_tile(name)[0]
        for held in self.hands[BOT]:
            if parse_tile(held)[0] == kind:
                self.hands[BOT].remove(held)
                return
        raise AssertionError(f"手牌にない牌を消費しようとしました: {name}")

    def _hand_without(self, name: str) -> list[str]:
        hand = list(self.hands[BOT])
        hand.remove(name)
        return hand

    def _apply_discard(self, reply: dict, drawn: str) -> int:
        assert reply["actor"] == BOT and reply["type"] == "dahai"
        pai = reply["pai"]
        assert pai in self.hands[BOT], f"手牌にない打牌: {pai} in {self.hands[BOT]}"
        self.hands[BOT].remove(pai)
        self.check_sync()
        return (BOT + 1) % 4

    def _bot_call(self, reply: dict, discarder: int, discarded: str) -> int:
        kind_type = reply["type"]
        if kind_type == "hora":
            assert reply["target"] == discarder
            assert _valid_hora(self.hands[BOT], self.melds, discarded, False, self.ctx)
            self.finished = True
            return BOT
        if kind_type == "chi":
            assert discarder == LEFT, "チーは上家の打牌だけ"
        assert kind_type in ("pon", "chi", "daiminkan"), reply
        for name in reply["consumed"]:
            self._remove_any(name)
        kinds = [parse_tile(n)[0] for n in reply["consumed"]] + [parse_tile(discarded)[0]]
        if kind_type == "pon":
            assert kinds.count(kinds[-1]) == 3
            self.melds.append((MELD_PON, parse_tile(discarded)[0]))
        elif kind_type == "daiminkan":
            assert kinds.count(kinds[-1]) == 4
            self.melds.append((MELD_KAN, parse_tile(discarded)[0]))
        else:
            self.melds.append((MELD_CHI, min(kinds)))
        echo = self.send(dict(reply))
        if kind_type == "daiminkan":
            tile = self.draw_for(BOT)
            return self._bot_turn(tile, after_draw=False) if tile else BOT
        assert echo["type"] == "dahai", f"鳴いた後は打牌する: {echo}"
        return self._apply_discard(echo, discarded)


@pytest.mark.parametrize("seed", range(ROUNDS))
def test_random_rounds_keep_the_bot_legal_and_in_sync(seed):
    referee = Referee(seed)
    referee.run()
