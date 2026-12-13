import random

# Разгон и Раскол — как на видео ANUBIS
RAZGON_STEP = 0.07  # +7% к урону за удар
RAZGON_MAX = 3.0    # максимум x3
RASKOL_EVERY = 3    # каждый 3-й удар
RASKOL_AMOUNT = 5   # -5 брони
RASKOL_TURNS = 3    # на 3 хода

def calc_hit(attacker, defender, state):
    # state = {"razgon": 1.0, "hits": 0, "armor_broken": 0, "armor_broken_turns": 0}
    # 1. Попал?
    hit_chance = max(10, min(95, 75 + (attacker["accuracy"] - defender["evasion"]) * 2))
    if random.randint(1, 100) > hit_chance:
        return {"result": "miss", "dmg": 0, "text": "Уворот!"}

    # 2. Броня с учётом Раскола
    eff_armor = max(0, defender["armor"] - state.get("armor_broken", 0))

    # 3. Урон с Разгоном
    base = max(1, attacker["damage"] - eff_armor)
    dmg = int(base * state.get("razgon", 1.0) * random.uniform(0.85, 1.15))

    # 4. Блок — только у героя
    blocked = False
    if defender.get("block", 0) > 0 and random.randint(1, 100) <= defender["block"]:
        dmg = max(1, dmg // 2)
        blocked = True

    # 5. Оглушение
    stunned = random.randint(1, 100) <= attacker.get("stun", 0)

    # 6. Обновляем Разгон и Раскол
    state["hits"] = state.get("hits", 0) + 1
    state["razgon"] = min(RAZGON_MAX, state.get("razgon", 1.0) + RAZGON_STEP)
    if state["hits"] % RASKOL_EVERY == 0:
        state["armor_broken"] = state.get("armor_broken", 0) + RASKOL_AMOUNT
        state["armor_broken_turns"] = RASKOL_TURNS

    defender["hp"] = max(0, defender["hp"] - dmg)
    return {"result": "block" if blocked else "hit", "dmg": dmg, "stunned": stunned, "razgon": round(state["razgon"], 2), "text": f"Урон {dmg}"}