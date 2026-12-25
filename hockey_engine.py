import random
from dataclasses import dataclass, field


def clamp(val: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(val, max_val))


@dataclass
class Player:
    name: str
    pos: str          # "F", "D", "G"
    shooting: int
    passing: int
    defense: int
    discipline: int
    goalie_skill: int = 80

    stamina: float = 100.0
    penalty_timer: int = 0

    goals: int = 0
    assists: int = 0
    shots: int = 0
    pim: int = 0
    plus_minus: int = 0
    toi: int = 0
    saves: int = 0
    goals_against: int = 0

    @property
    def points(self) -> int:
        return self.goals + self.assists

    @property
    def eff_factor(self) -> float:
        return 0.65 + 0.35 * (self.stamina / 100.0)


@dataclass
class Team:
    name: str
    forward_lines: list[list[Player]]
    defense_pairs: list[list[Player]]
    goalies: list[Player]
    active_goalie_idx: int = 0
    empty_net: bool = False
    score: int = 0
    shots: int = 0
    scorers: list[str] = field(default_factory=list)

    @property
    def current_goalie(self) -> Player:
        return self.goalies[self.active_goalie_idx]

    @property
    def all_skaters(self) -> list[Player]:
        return [p for line in self.forward_lines for p in line] + \
               [p for pair in self.defense_pairs for p in pair]

    @property
    def active_penalty_mins(self) -> int:
        return max((p.penalty_timer for p in self.all_skaters), default=0)

    def rest_all(self, full: bool = False):
        for p in self.all_skaters:
            p.stamina = 100.0 if full else min(100.0, p.stamina + 12.0)

    def pick_on_ice_unit(self, num_f: int, num_d: int, is_special_team: bool = False) -> list[Player]:
        f_weights = [1.22, 1.08, 0.94, 0.82] if not is_special_team else [1.35, 1.12, 0.80, 0.65]
        d_weights = [1.18, 1.00, 0.85] if not is_special_team else [1.30, 1.05, 0.75]

        best_f_group = []
        best_f_score = -1.0
        for idx, line in enumerate(self.forward_lines):
            avail = [p for p in line if p.penalty_timer == 0]
            if not avail:
                continue
            avg_stam = sum(p.stamina for p in avail) / len(avail)
            w = f_weights[idx] if idx < len(f_weights) else 0.75
            score = avg_stam * w
            if score > best_f_score:
                best_f_score = score
                best_f_group = avail

        if len(best_f_group) > num_f:
            best_f_group = sorted(best_f_group, key=lambda p: p.stamina, reverse=True)[:num_f]
        elif len(best_f_group) < num_f:
            others = [p for l in self.forward_lines for p in l if p.penalty_timer == 0 and p not in best_f_group]
            others.sort(key=lambda p: (p.shooting + p.passing) * 0.4 + p.stamina * 0.6, reverse=True)
            best_f_group.extend(others[:num_f - len(best_f_group)])

        best_d_group = []
        best_d_score = -1.0
        for idx, pair in enumerate(self.defense_pairs):
            avail = [p for p in pair if p.penalty_timer == 0]
            if not avail:
                continue
            avg_stam = sum(p.stamina for p in avail) / len(avail)
            w = d_weights[idx] if idx < len(d_weights) else 0.75
            score = avg_stam * w
            if score > best_d_score:
                best_d_score = score
                best_d_group = avail

        if len(best_d_group) > num_d:
            best_d_group = sorted(best_d_group, key=lambda p: p.stamina, reverse=True)[:num_d]
        elif len(best_d_group) < num_d:
            others = [p for pr in self.defense_pairs for p in pr if p.penalty_timer == 0 and p not in best_d_group]
            others.sort(key=lambda p: p.stamina, reverse=True)
            best_d_group.extend(others[:num_d - len(best_d_group)])

        return best_f_group + best_d_group


def _make_event(minute: int | str, ev_type: str, text: str) -> dict:
    return {"minute": minute, "type": ev_type, "text": text}


def check_goalie_substitution(def_team: Team, att_team: Team, minute: int, events: list[dict]):
    if def_team.active_goalie_idx != 0 or len(def_team.goalies) < 2 or def_team.empty_net:
        return

    g = def_team.current_goalie
    shots_faced = g.saves + g.goals_against
    sv_pct = (g.saves / shots_faced) if shots_faced > 0 else 1.0
    deficit = att_team.score - def_team.score

    should_pull = (
        g.goals_against >= 5
        or (deficit >= 2 and g.goals_against >= 4)
        or (deficit >= 2 and g.goals_against >= 3 and sv_pct < 0.82)
    )

    if should_pull:
        def_team.active_goalie_idx = 1
        backup = def_team.current_goalie
        events.append(_make_event(
            minute, "goalie_sub",
            f"🔄 **ЗАМЕНА ВРАТАРЯ ({def_team.name}):** {g.name} покидает лёд "
            f"({g.goals_against} проп., {sv_pct*100:.0f}% сейвов). В игре — {backup.name}!"
        ))


def manage_empty_net(team: Team, opp: Team, minute: int, is_overtime: bool, events: list[dict]):
    if is_overtime or minute < 59:
        return

    deficit = opp.score - team.score
    should_be_empty = 1 <= deficit <= 2

    if should_be_empty and not team.empty_net:
        team.empty_net = True
        events.append(_make_event(
            minute, "empty_net",
            f"🥅 **ПУСТЫЕ ВОРОТА ({team.name}):** {team.current_goalie.name} уходит на скамейку, выходит 6-й полевой!"
        ))
    elif not should_be_empty and team.empty_net:
        team.empty_net = False
        events.append(_make_event(
            minute, "empty_net",
            f"🧤 **ВОЗВРАТ ВРАТАРЯ ({team.name}):** {team.current_goalie.name} возвращается в рамку."
        ))


def update_stamina_and_penalties(team: Team, on_ice: list[Player], is_overtime: bool):
    if not team.empty_net:
        team.current_goalie.toi += 1

    on_ice_set = set(id(p) for p in on_ice)
    for p in team.all_skaters:
        drain = (42.0 if is_overtime else 38.0) if p.pos == "F" else (34.0 if is_overtime else 28.0)
        rec = 12.0 if p.pos == "F" else 13.0

        if id(p) in on_ice_set:
            p.toi += 1
            p.stamina = max(15.0, p.stamina - drain)
        else:
            p.stamina = min(100.0, p.stamina + rec)

        if p.penalty_timer > 0:
            p.penalty_timer -= 1


def simulate_minute(team_a: Team, team_b: Team, minute: int, is_overtime: bool = False) -> tuple[list[dict], bool]:
    events: list[dict] = []

    manage_empty_net(team_a, team_b, minute, is_overtime, events)
    manage_empty_net(team_b, team_a, minute, is_overtime, events)

    pen_a = team_a.active_penalty_mins > 0
    pen_b = team_b.active_penalty_mins > 0

    def get_counts(is_ot: bool, my_pen: bool, empty_net: bool) -> tuple[int, int]:
        if is_ot:
            return (2, 1) if not my_pen else (1, 1)
        f, d = (2, 2) if my_pen else (3, 2)
        if empty_net:
            f += 1
        return (f, d)

    fa, da = get_counts(is_overtime, pen_a, team_a.empty_net)
    fb, db = get_counts(is_overtime, pen_b, team_b.empty_net)

    unit_a = team_a.pick_on_ice_unit(fa, da, is_special_team=(pen_a or pen_b or team_a.empty_net))
    unit_b = team_b.pick_on_ice_unit(fb, db, is_special_team=(pen_a or pen_b or team_b.empty_net))

    base_pen_prob = 0.03 if is_overtime else 0.06
    for team, unit in ((team_a, unit_a), (team_b, unit_b)):
        if team.active_penalty_mins == 0 and unit:
            avg_disc = sum(p.discipline * p.eff_factor for p in unit) / len(unit)
            pen_prob = clamp(base_pen_prob + (80 - avg_disc) * 0.0012, 0.01, 0.14)
            if random.random() < pen_prob:
                weights = [max(1.0, 110.0 - p.discipline * p.eff_factor) for p in unit]
                offender = random.choices(unit, weights=weights, k=1)[0]
                offender.penalty_timer = 2
                offender.pim += 2
                events.append(_make_event(
                    minute, "penalty",
                    f"⏱️ **УДАЛЕНИЕ ({team.name}):** {offender.name} — 2 мин."
                ))
                unit.remove(offender)

    pen_a = team_a.active_penalty_mins > 0
    pen_b = team_b.active_penalty_mins > 0

    for att, def_team, att_unit, def_unit, att_pen, def_pen in (
        (team_a, team_b, unit_a, unit_b, pen_a, pen_b),
        (team_b, team_a, unit_b, unit_a, pen_b, pen_a),
    ):
        if not att_unit or not def_unit:
            continue

        on_pp = not att_pen and def_pen
        on_pk = att_pen and not def_pen
        four_on_four = att_pen and def_pen

        att_skill = sum((p.shooting * 0.55 + p.passing * 0.45) * p.eff_factor for p in att_unit) / len(att_unit)
        def_skill = sum(p.defense * p.eff_factor for p in def_unit) / len(def_unit)

        base_shot = 0.65 if is_overtime else 0.44
        shot_prob = base_shot + (att_skill - def_skill) * 0.005

        if on_pp:
            shot_prob += 0.35
        elif on_pk:
            shot_prob *= 0.35
        elif four_on_four:
            shot_prob += 0.10

        if att.empty_net:
            shot_prob += 0.25
        if def_team.empty_net:
            shot_prob *= 0.45

        shot_prob = clamp(shot_prob, 0.05, 0.92)

        if random.random() < shot_prob:
            shooter_weights = [
                max(1.0, p.shooting * p.eff_factor * (1.6 if p.pos == "F" else 0.7))
                for p in att_unit
            ]
            shooter = random.choices(att_unit, weights=shooter_weights, k=1)[0]
            avg_passing = sum(p.passing * p.eff_factor for p in att_unit) / len(att_unit)

            if def_team.empty_net:
                goal_prob = clamp(0.68 - (def_skill - 75) * 0.005, 0.45, 0.85)
                is_goal = random.random() < goal_prob
                if is_goal:
                    shooter.shots += 1
                    att.shots += 1
            else:
                shooter.shots += 1
                att.shots += 1
                base_goal = 0.12 if is_overtime else 0.092
                goal_prob = (
                    base_goal
                    + (shooter.shooting * shooter.eff_factor - def_team.current_goalie.goalie_skill) * 0.0018
                    + (avg_passing - 78) * 0.0008
                )
                if on_pp:
                    goal_prob += 0.05
                if att.empty_net:
                    goal_prob += 0.03
                goal_prob = clamp(goal_prob, 0.03, 0.34)
                is_goal = random.random() < goal_prob

            if is_goal:
                att.score += 1
                shooter.goals += 1
                if not def_team.empty_net:
                    def_team.current_goalie.goals_against += 1

                teammates = [p for p in att_unit if p is not shooter]
                assisters: list[Player] = []
                roll_assist = random.random()
                num_assists = 2 if (roll_assist < 0.62 and len(teammates) >= 2) else (1 if (roll_assist < 0.92 and teammates) else 0)

                pool = teammates.copy()
                for _ in range(num_assists):
                    w_pass = [max(1.0, p.passing * p.eff_factor) for p in pool]
                    assister = random.choices(pool, weights=w_pass, k=1)[0]
                    assister.assists += 1
                    assisters.append(assister)
                    pool.remove(assister)

                if not on_pp:
                    for p in att_unit:
                        p.plus_minus += 1
                    for p in def_unit:
                        p.plus_minus -= 1

                tags = []
                if on_pp:
                    tags.append("Б")
                elif on_pk:
                    tags.append("М")
                if def_team.empty_net:
                    tags.append("ПВ")
                tag_str = f" ({', '.join(tags)})" if tags else ""

                assist_str = f" ({', '.join(a.name for a in assisters)})" if assisters else " (без передач)"
                att.scorers.append(f"{shooter.name}{assist_str} {minute}'{tag_str}")
                events.append(_make_event(
                    minute, "goal",
                    f"🚨 **ГОЛ! {att.name}:** {shooter.name}{assist_str}{tag_str} — **{team_a.score}:{team_b.score}**"
                ))

                if on_pp:
                    for p in def_team.all_skaters:
                        p.penalty_timer = 0
                    events.append(_make_event(
                        minute, "info",
                        f"⚡ Штраф команды {def_team.name} завершён досрочно."
                    ))

                if is_overtime:
                    update_stamina_and_penalties(team_a, unit_a, is_overtime)
                    update_stamina_and_penalties(team_b, unit_b, is_overtime)
                    return events, True

                check_goalie_substitution(def_team, att, minute, events)
                manage_empty_net(att, def_team, minute, is_overtime, events)
                manage_empty_net(def_team, att, minute, is_overtime, events)
            else:
                if not def_team.empty_net:
                    def_team.current_goalie.saves += 1

    update_stamina_and_penalties(team_a, unit_a, is_overtime)
    update_stamina_and_penalties(team_b, unit_b, is_overtime)
    return events, False


def simulate_shootout_generator(team_a: Team, team_b: Team):
    shooters_a = sorted(team_a.all_skaters, key=lambda p: p.shooting, reverse=True)
    shooters_b = sorted(team_b.all_skaters, key=lambda p: p.shooting, reverse=True)

    goals_a, goals_b = 0, 0
    idx_a, idx_b = 0, 0

    yield [_make_event("Б", "info", "🏒 **Серия послематчевых буллитов!**")]

    for r in range(1, 4):
        round_events = []
        for team, opp, shooters, is_a in (
            (team_a, team_b, shooters_a, True),
            (team_b, team_a, shooters_b, False),
        ):
            idx = idx_a if is_a else idx_b
            shooter = shooters[idx % len(shooters)]
            if is_a:
                idx_a += 1
            else:
                idx_b += 1

            prob = clamp(0.32 + (shooter.shooting - opp.current_goalie.goalie_skill) * 0.004, 0.15, 0.55)
            scored = random.random() < prob
            if scored:
                if is_a:
                    goals_a += 1
                else:
                    goals_b += 1
            icon = "✅ ГОЛ!" if scored else "❌ Сейв!"
            round_events.append(_make_event(
                f"Б{r}", "shootout",
                f"Раунд {r} ({team.name}): {shooter.name} — {icon} **[{goals_a}:{goals_b}]**"
            ))
        yield round_events

        rem = 3 - r
        if goals_a > goals_b + rem or goals_b > goals_a + rem:
            break

    extra = 4
    while goals_a == goals_b:
        round_events = []
        for team, opp, shooters, is_a in (
            (team_a, team_b, shooters_a, True),
            (team_b, team_a, shooters_b, False),
        ):
            idx = idx_a if is_a else idx_b
            shooter = shooters[idx % len(shooters)]
            if is_a:
                idx_a += 1
            else:
                idx_b += 1

            prob = clamp(0.32 + (shooter.shooting - opp.current_goalie.goalie_skill) * 0.004, 0.15, 0.55)
            scored = random.random() < prob
            if scored:
                if is_a:
                    goals_a += 1
                else:
                    goals_b += 1
            icon = "✅ ГОЛ!" if scored else "❌ Мимо/сейв!"
            round_events.append(_make_event(
                f"Б{extra}", "shootout",
                f"Раунд {extra} ({team.name}): {shooter.name} — {icon} **[{goals_a}:{goals_b}]**"
            ))
        yield round_events
        extra += 1

    winner = team_a if goals_a > goals_b else team_b
    winner.score += 1
    yield [_make_event("Б", "goal", f"🏆 **Победа по буллитам:** {winner.name} ({goals_a}:{goals_b})!")]


def play_match_generator(team_a: Team, team_b: Team):
    """Генератор матча: отдаёт состояние после каждой игровой минуты."""
    for period in range(1, 4):
        start_min = (period - 1) * 20 + 1
        end_min = period * 20
        for minute in range(start_min, end_min + 1):
            events, _ = simulate_minute(team_a, team_b, minute)
            yield {
                "stage": f"{period}-й период",
                "minute": minute,
                "events": events,
                "result_note": "Основное время",
                "finished": False,
            }

        team_a.rest_all(full=True)
        team_b.rest_all(full=True)
        yield {
            "stage": f"Перерыв после {period}-го периода",
            "minute": end_min,
            "events": [_make_event(end_min, "period_end", f"🔔 **Конец {period}-го периода:** {team_a.name} {team_a.score}:{team_b.score} {team_b.name}")],
            "result_note": "Основное время",
            "finished": False,
        }

    team_a.empty_net = False
    team_b.empty_net = False
    result_note = "Основное время"

    if team_a.score == team_b.score:
        for p in team_a.all_skaters + team_b.all_skaters:
            p.penalty_timer = 0
        yield {
            "stage": "Овертайм (3 на 3)",
            "minute": 60,
            "events": [_make_event(60, "info", "🔥 **Ничья! Начинается овертайм 5 минут (формат 3 на 3)**")],
            "result_note": "ОТ",
            "finished": False,
        }

        ot_goal = False
        for minute in range(61, 66):
            events, ot_goal = simulate_minute(team_a, team_b, minute, is_overtime=True)
            yield {
                "stage": "Овертайм (3 на 3)",
                "minute": minute,
                "events": events,
                "result_note": "ОТ",
                "finished": False,
            }
            if ot_goal:
                result_note = "ОТ"
                break

        if not ot_goal:
            result_note = "Б"
            for round_events in simulate_shootout_generator(team_a, team_b):
                yield {
                    "stage": "Серия буллитов",
                    "minute": 65,
                    "events": round_events,
                    "result_note": "Б",
                    "finished": False,
                }

    yield {
        "stage": "Матч завершён",
        "minute": 60 if result_note == "Основное время" else 65,
        "events": [_make_event("ИТОГ", "period_end", f"🏁 **Финальная сирена!** {team_a.name} {team_a.score}:{team_b.score} {team_b.name} ({result_note})")],
        "result_note": result_note,
        "finished": True,
    }


def create_default_teams(
    starter_a_idx: int = 0,
    starter_b_idx: int = 0,
    form_a: int = 0,
    form_b: int = 0,
) -> tuple[Team, Team]:
    def F(name, sh, pa, df, dis, mod=0):
        return Player(name, "F", int(clamp(sh + mod, 50, 99)), int(clamp(pa + mod, 50, 99)), int(clamp(df + mod, 50, 99)), dis)

    def D(name, sh, pa, df, dis, mod=0):
        return Player(name, "D", int(clamp(sh + mod, 50, 99)), int(clamp(pa + mod, 50, 99)), int(clamp(df + mod, 50, 99)), dis)

    def G(name, skill):
        return Player(name, "G", 0, 0, 0, 95, goalie_skill=skill)

    goalies_a = [G("Василевский", 87), G("Бобровский", 84)]
    if starter_a_idx == 1:
        goalies_a = [goalies_a[1], goalies_a[0]]

    goalies_b = [G("Шестёркин", 87), G("Оттинджер", 83)]
    if starter_b_idx == 1:
        goalies_b = [goalies_b[1], goalies_b[0]]

    red_stars = Team(
        name="Красные Звёзды",
        forward_lines=[
            [F("Овечкин", 94, 80, 74, 80, form_a), F("Малкин", 85, 89, 77, 70, form_a), F("Кучеров", 88, 95, 75, 82, form_a)],
            [F("Капризов", 87, 86, 76, 85, form_a), F("Дацюк", 81, 92, 90, 95, form_a), F("Панарин", 86, 90, 74, 86, form_a)],
            [F("Тарасенко", 83, 78, 75, 84, form_a), F("Барбашев", 76, 77, 82, 78, form_a), F("Ничушкин", 79, 76, 83, 82, form_a)],
            [F("Марченко", 78, 74, 77, 84, form_a), F("Воронков", 74, 72, 81, 70, form_a), F("Подколзин", 72, 73, 80, 80, form_a)],
        ],
        defense_pairs=[
            [D("Сергачёв", 78, 82, 84, 75, form_a), D("Орлов", 76, 80, 85, 82, form_a)],
            [D("Гавриков", 70, 74, 86, 85, form_a), D("Проворов", 74, 77, 82, 84, form_a)],
            [D("Романов", 71, 73, 81, 72, form_a), D("Зайцев", 69, 72, 79, 80, form_a)],
        ],
        goalies=goalies_a,
    )

    northern_bears = Team(
        name="Северные Медведи",
        forward_lines=[
            [F("Макдэвид", 91, 96, 80, 85, form_b), F("Кросби", 87, 92, 86, 84, form_b), F("Мэттьюс", 95, 82, 82, 88, form_b)],
            [F("Маккиннон", 90, 88, 79, 78, form_b), F("Пойнт", 85, 84, 80, 86, form_b), F("Марнер", 81, 91, 83, 88, form_b)],
            [F("Хайман", 80, 76, 81, 82, form_b), F("О'Райлли", 77, 80, 88, 92, form_b), F("Уилсон", 76, 74, 80, 62, form_b)],
            [F("Беннетт", 76, 73, 80, 66, form_b), F("Сирелли", 73, 76, 85, 86, form_b), F("Перри", 75, 74, 77, 68, form_b)],
        ],
        defense_pairs=[
            [D("Макар", 86, 90, 85, 88, form_b), D("Хедман", 80, 85, 89, 84, form_b)],
            [D("Фокс", 78, 87, 84, 86, form_b), D("Славин", 70, 76, 91, 94, form_b)],
            [D("Макэвой", 76, 80, 85, 76, form_b), D("Труба", 74, 74, 81, 68, form_b)],
        ],
        goalies=goalies_b,
    )

    return red_stars, northern_bears