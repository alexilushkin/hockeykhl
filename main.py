import random
import time
from dataclasses import dataclass, field


@dataclass
class Team:
    name: str
    attack: int  # 1-100
    defense: int  # 1-100
    goalie: int  # 1-100
    players: list[str]
    score: int = 0
    shots: int = 0
    penalty_mins: int = 0
    scorers: list[str] = field(default_factory=list)


def clamp(val: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(val, max_val))


def simulate_minute(
        team_a: Team,
        team_b: Team,
        minute: int,
        is_overtime: bool = False
) -> bool:
    """Симулирует одну игровую минуту. Возвращает True, если забит гол (полезно для овертайма)."""

    # 1. Проверяем возможность удалений (в овертайме реже)
    pen_chance = 0.03 if is_overtime else 0.06
    for team, opp in ((team_a, team_b), (team_b, team_a)):
        if team.penalty_mins == 0 and random.random() < pen_chance:
            team.penalty_mins = 2
            player = random.choice(team.players)
            print(f"  [{minute:02d}'] УДАЛЕНИЕ ({team.name}): {player} отправляется на скамейку штрафников (2 мин).")

    # 2. Симулируем атакующие действия для обеих команд
    for att, def_team in ((team_a, team_b), (team_b, team_a)):
        on_pp = att.penalty_mins == 0 and def_team.penalty_mins > 0
        on_pk = att.penalty_mins > 0 and def_team.penalty_mins == 0
        four_on_four = att.penalty_mins > 0 and def_team.penalty_mins > 0

        # Вероятность броска в створ за эту минуту
        base_shot = 0.65 if is_overtime else 0.44
        shot_prob = base_shot + (att.attack - def_team.defense) * 0.004

        if on_pp:
            shot_prob += 0.35
        elif on_pk:
            shot_prob *= 0.35
        elif four_on_four:
            shot_prob += 0.10

        shot_prob = clamp(shot_prob, 0.05, 0.90)

        # Проверяем, был ли бросок
        if random.random() < shot_prob:
            att.shots += 1

            # Вероятность гола при броске (~9-10% в среднем по хоккею)
            base_goal = 0.12 if is_overtime else 0.092
            goal_prob = base_goal + (att.attack - def_team.goalie) * 0.0015
            if on_pp:
                goal_prob += 0.05
            goal_prob = clamp(goal_prob, 0.03, 0.30)

            if random.random() < goal_prob:
                att.score += 1
                scorer = random.choice(att.players)
                tag = " (Б)" if on_pp else (" (М)" if on_pk else "")
                att.scorers.append(f"{scorer} {minute}'{tag}")
                print(f"  [{minute:02d}'] ГОЛ! {att.name} — {scorer}{tag}! Счёт: {team_a.score}:{team_b.score}")

                # Если гол забит в большинстве, малый штраф сгорает
                if on_pp:
                    def_team.penalty_mins = 0
                    print(f"         Штраф игрока {def_team.name} завершён досрочно.")

                if is_overtime:
                    return True  # Мгновенная смерть в овертайме

    # 3. Уменьшаем время штрафов в конце минуты
    if team_a.penalty_mins > 0:
        team_a.penalty_mins -= 1
    if team_b.penalty_mins > 0:
        team_b.penalty_mins -= 1

    return False


def simulate_shootout(team_a: Team, team_b: Team) -> Team:
    """Симуляция серии послематчевых буллитов (3 попытки + до победы)."""
    print("\n--- СЕРИЯ БУЛЛИТОВ ---")
    goals_a, goals_b = 0, 0
    rounds = 3

    for r in range(1, rounds + 1):
        for team, opp, is_a in ((team_a, team_b, True), (team_b, team_a, False)):
            shooter = random.choice(team.players)
            # Шанс реализации буллита ~30-35%
            prob = clamp(0.32 + (team.attack - opp.goalie) * 0.003, 0.15, 0.55)
            scored = random.random() < prob
            if scored:
                if is_a:
                    goals_a += 1
                else:
                    goals_b += 1
            res = "ГОЛ!" if scored else "вратарь спасает!"
            print(f"  Раунд {r} ({team.name}): {shooter} — {res} [{goals_a}:{goals_b}]")

        # Проверка досрочной победы в первых 3 раундах
        rem_a = rounds - r
        rem_b = rounds - r
        if goals_a > goals_b + rem_b or goals_b > goals_a + rem_a:
            break

    # Если после 3 раундов ничья — броски до первого промаха
    extra_round = 4
    while goals_a == goals_b:
        for team, opp, is_a in ((team_a, team_b, True), (team_b, team_a, False)):
            shooter = random.choice(team.players)
            prob = clamp(0.32 + (team.attack - opp.goalie) * 0.003, 0.15, 0.55)
            scored = random.random() < prob
            if scored:
                if is_a:
                    goals_a += 1
                else:
                    goals_b += 1
            res = "ГОЛ!" if scored else "мимо/сейв!"
            print(f"  Раунд {extra_round} ({team.name}): {shooter} — {res} [{goals_a}:{goals_b}]")
        extra_round += 1

    winner = team_a if goals_a > goals_b else team_b
    winner.score += 1  # Победный буллит добавляется в итоговый протокол
    print(f"Победа по буллитам: {winner.name} ({goals_a}:{goals_b})")
    return winner


def play_match(team_a: Team, team_b: Team, delay: float = 0.0):
    print(f"=== МАТЧ НАЧИНАЕТСЯ: {team_a.name} vs {team_b.name} ===\n")

    # 3 периода по 20 минут
    for period in range(1, 4):
        print(f"--- {period}-й ПЕРИОД ---")
        start_min = (period - 1) * 20 + 1
        end_min = period * 20
        for minute in range(start_min, end_min + 1):
            simulate_minute(team_a, team_b, minute)
            if delay > 0:
                time.sleep(delay)
        print(f"Итог {period}-го периода: {team_a.name} {team_a.score} : {team_b.score} {team_b.name}\n")

    result_note = "Основное время"

    # Овертайм (5 минут, 3 на 3)
    if team_a.score == team_b.score:
        print("--- ОВЕРТАЙМ (5 минут, 3 на 3) ---")
        team_a.penalty_mins = 0
        team_b.penalty_mins = 0
        ot_goal = False
        for minute in range(61, 66):
            if simulate_minute(team_a, team_b, minute, is_overtime=True):
                ot_goal = True
                result_note = "ОТ"
                break
            if delay > 0:
                time.sleep(delay)

        # Буллиты, если в ОТ не забили
        if not ot_goal:
            simulate_shootout(team_a, team_b)
            result_note = "Б"

    # Итоговая статистика
    print("\n================ ИТОГИ МАТЧА ================")
    print(f"{team_a.name} {team_a.score} : {team_b.score} {team_b.name} ({result_note})")
    print(f"Броски в створ: {team_a.shots} — {team_b.shots}")

    if team_a.scorers:
        print(f"Шайбы {team_a.name}: {', '.join(team_a.scorers)}")
    if team_b.scorers:
        print(f"Шайбы {team_b.name}: {', '.join(team_b.scorers)}")
    print("=============================================")


if __name__ == "__main__":
    # Создаём две команды
    red_machine = Team(
        name="Красные Звёзды",
        attack=85,
        defense=80,
        goalie=82,
        players=["Овечкин", "Кучеров", "Панарин", "Капризов", "Сергачёв", "Малкин"]
    )

    maple_bears = Team(
        name="Северные Медведи",
        attack=83,
        defense=82,
        goalie=84,
        players=["Макдэвид", "Мэттьюс", "Маккиннон", "Макар", "Кросби", "Марнер"]
    )

    # delay=0.1 добавит паузу между минутами для эффекта прямой трансляции
    play_match(red_machine, maple_bears, delay=0.05)