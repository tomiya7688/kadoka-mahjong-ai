from mahjong_app.league import (
    AiEntry,
    Registry,
    schedule_random,
    schedule_round_robin,
    schedule_specified,
)


# JSON-like comment
# {
#   "責務": { "_registry": "テスト用に、名前の列の AI を登録した台帳を作る" },
#   "処理": ["名前ごとに、既定のプリセットで AiEntry を登録する"],
#   "引数": { "names": "登録する AI の名前の列" },
#   "戻り値": { "registry": "登録済みの台帳" }
# }
def _registry(*names):
    registry = Registry()
    for name in names:
        registry.add(AiEntry(name=name, version=1, spec=f"{name}.py:decide", rules="jantama_ranked"))
    return registry


# JSON-like comment
# {
#   "責務": { "_changed_seats": "2つの対戦の座席の並びで、名前が違う座席の番号の列を返す" },
#   "処理": ["座席0〜3を順に比べ、名前が違う座席の番号を集める"],
#   "引数": {
#     "first": "1局目の座席の名前の列",
#     "second": "2局目の座席の名前の列"
#   },
#   "戻り値": { "seats": "名前が違う座席の番号の列" }
# }
def _changed_seats(first, second):
    return [seat for seat in range(4) if first[seat] != second[seat]]


# JSON-like comment
# {
#   "責務": { "_assert_seat_swap": "同じ4人の2局が、座席を2つだけ入れ替えた並びになっていることを確かめる" },
#   "処理": [
#     "2局の座席の名前の集合が同じことを確かめる",
#     "変わった座席が2つだけで、それぞれの名前が互いの座席に入っていることを確かめる"
#   ],
#   "引数": {
#     "first": "1局目の座席の名前の列",
#     "second": "2局目の座席の名前の列"
#   },
#   "戻り値": [],
#   "エラー": { "AssertionError": "座席の入れ替えになっていない" }
# }
def _assert_seat_swap(first, second):
    assert set(first) == set(second)
    changed = _changed_seats(first, second)
    assert len(changed) == 2
    a, b = changed
    assert first[a] == second[b] and first[b] == second[a]


# JSON-like comment
# {
#   "責務": { "test_round_robin_second_game_swaps_seats": "総当たりで、同じ4人の連続する2局が座席の入れ替えになることを確かめる" },
#   "引数": {},
#   "処理": [
#     "5人の登録で総当たりの列を作る",
#     "2局ずつ組にし、各組の2局の座席を比べる",
#     "2局目が1局目と座席の入れ替えになっていることを確かめる（同じ座席の組み合わせにならない）"
#   ],
#   "戻り値": [],
#   "期待": "全ての2局の組が座席の入れ替えになり、対戦の数は 5組×24通りのまま"
# }
def test_round_robin_second_game_swaps_seats():
    groups = list(schedule_round_robin(_registry("a", "b", "c", "d", "e")))
    assert len(groups) == 5 * 24
    for first_index in range(0, len(groups), 2):
        first, second = groups[first_index], groups[first_index + 1]
        _assert_seat_swap(first, second)
        assert first != second


# JSON-like comment
# {
#   "責務": { "test_specified_second_game_swaps_seats": "指定の組で、同じ4人の2局が座席の入れ替えになることを確かめる" },
#   "引数": {},
#   "処理": [
#     "1組の4人を、2局ずつ指定して対戦の列を作る",
#     "1局目と2局目の座席を比べる"
#   ],
#   "戻り値": [],
#   "期待": "2局目が1局目と座席の入れ替えになり、同じ座席の組み合わせにならない"
# }
def test_specified_second_game_swaps_seats():
    registry = _registry("a", "b", "c", "d")
    groups = schedule_specified(registry, [("a", "b", "c", "d")], 2)
    assert len(groups) == 2
    _assert_seat_swap(groups[0], groups[1])
    assert groups[0] != groups[1]


# JSON-like comment
# {
#   "責務": { "test_random_same_seed_gives_same_groups": "ランダムの対戦は、同じシードと同じ登録なら、同じ結果になることを確かめる" },
#   "引数": {},
#   "処理": [
#     "5人の登録で、同じシードの対戦を2回作る",
#     "2回の結果を比べる"
#   ],
#   "戻り値": [],
#   "期待": "2回の結果が完全に一致する"
# }
def test_random_same_seed_gives_same_groups():
    registry = _registry("a", "b", "c", "d", "e")
    assert schedule_random(registry, 40, seed=11) == schedule_random(registry, 40, seed=11)


# JSON-like comment
# {
#   "責務": { "test_random_different_seeds_can_change_order": "ランダムの対戦は、シードが違えば順序が変わり得ることを確かめる" },
#   "引数": {},
#   "処理": [
#     "5人の登録で、シードを変えて5通りの対戦を作る",
#     "作った結果の種類を数える"
#   ],
#   "戻り値": [],
#   "期待": "少なくとも2通り以上の異なる列になる（同じ列しか出ないなら誤り）"
# }
def test_random_different_seeds_can_change_order():
    registry = _registry("a", "b", "c", "d", "e")
    results = {tuple(schedule_random(registry, 40, seed=seed)) for seed in range(1, 6)}
    assert len(results) >= 2


# JSON-like comment
# {
#   "責務": { "test_random_pairs_keep_four_distinct_players": "ランダムの対戦の各局が、4人の異なる名前を持つことを確かめる" },
#   "引数": {},
#   "処理": ["5人の登録で、ランダムの対戦を作る", "各局の4人が全て異なることを確かめる"],
#   "戻り値": [],
#   "期待": "全ての局が4人の異なる名前になる"
# }
def test_random_pairs_keep_four_distinct_players():
    registry = _registry("a", "b", "c", "d", "e")
    for group in schedule_random(registry, 60, seed=5):
        assert len(set(group)) == 4
