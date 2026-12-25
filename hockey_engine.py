import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path


ICE_X_MIN, ICE_X_MAX = 2.0, 118.0
ICE_Y_MIN, ICE_Y_MAX = 7.0, 53.0
GOAL_LEFT_X, GOAL_RIGHT_X = 8.0, 112.0
GOAL_Y = 30.0

BASE_DIR = Path(__file__).parent
TEAMS_FILE = BASE_DIR / "teams.json"
KHL_TEAMS_FILE = BASE_DIR / "khl_teams.json"
FREE_AGENTS_FILE = BASE_DIR / "free_agents.json"


def clamp(val: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(val, max_val))


def dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


@dataclass
class Player:
    pid: int
    name: str
    pos: str          # "F", "D", "G"
    shooting: int
    passing: int
    defense: int
    discipline: int
    goalie_skill: int = 80
    lane: int = 1     # 0=верх, 1=центр, 2=низ

    x: float = 60.0
    y: float = 30.0
    stamina: float = 100.0
    penalty_timer: int = 0

    goals: int = 0
    assists: int = 0
    shots: int = 0
    pim: int = 0
    plus_minus: int = 0
    toi_sec: int = 0
    saves: int = 0
    goals_against: int = 0

    @property
    def points(self) -> int:
        return self.goals + self.assists

    @property
    def eff_factor(self) -> float:
        return 0.68 + 0.32 * (self.stamina / 100.0)


@dataclass
class Team:
    tid: int
    name: str
    short_name: str
    color: str
    forward_lines: list[list[Player]]
    defense_pairs: list[list[Player]]
    goalies: list[Player]
    logo: str = ""
    active_goalie_idx: int = 0
    empty_net: bool = False
    score: int = 0
    shots: int = 0
    scorers: list[str] = field(default_factory=list)
    leaving_skaters: list[Player] = field(default_factory=list)

    @property
    def bench_x(self) -> float:
        return 42.0 if self.tid == 0 else 78.0

    @property
    def current_goalie(self) -> Player:
        return self.goalies[self.active_goalie_idx]

    @property
    def all_skaters(self) -> list[Player]:
        return [p for line in self.forward_lines for p in line] + \
               [p for pair in self.defense_pairs for p in pair]

    @property
    def penalized_skaters(self) -> list[Player]:
        return [p for p in self.all_skaters if p.penalty_timer > 0]

    @property
    def active_penalty_secs(self) -> int:
        return max((p.penalty_timer for p in self.all_skaters), default=0)

    def get_ratings(self) -> dict[str, int]:
        skaters = self.all_skaters
        att = round(sum((p.shooting + p.passing) / 2 for p in skaters) / len(skaters))
        df = round(sum(p.defense for p in skaters) / len(skaters))
        gk = round(max(g.goalie_skill for g in self.goalies))
        return {"att": att, "def": df, "gk": gk}

    def rest_all(self, full: bool = False):
        for p in self.all_skaters:
            p.stamina = 100.0 if full else min(100.0, p.stamina + 15.0)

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
            score = avg_stam * f_weights[idx]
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
            score = avg_stam * d_weights[idx]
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


class PuckState:
    def __init__(self):
        self.x = 60.0
        self.y = 30.0
        self.vx = 0.0
        self.vy = 0.0
        self.owner: Player | None = None
        self.owner_team: int | None = None
        self.carrier_target: tuple[float, float] | None = None
        self.pass_target: Player | None = None
        self.is_shot: bool = False
        self.shooter: Player | None = None
        self.shooting_team: int | None = None
        self.shot_origin_dist: float = 15.0
        self.shot_target_x: float = 0.0
        self.shot_target_y: float = 30.0
        self.touch_history: list[Player] = []
        self.pass_cooldown: int = 0
        self.steal_cooldown: int = 0
        self.shot_cooldown: int = 0


def pick_carrier_route(owner: Player, tid: int) -> tuple[float, float]:
    opp_goal_x = GOAL_RIGHT_X if tid == 0 else GOAL_LEFT_X
    dir_x = 1.0 if tid == 0 else -1.0

    if owner.pos == "D":
        tx = opp_goal_x - random.uniform(24.0, 32.0) * dir_x
        ty = 18.0 if owner.lane == 0 else 42.0
        return tx, ty + random.uniform(-4.0, 4.0)

    style = random.random()
    if style < 0.35:
        tx = opp_goal_x - random.uniform(14.0, 22.0) * dir_x
        ty = {0: random.uniform(11.0, 19.0), 1: random.uniform(22.0, 38.0), 2: random.uniform(41.0, 49.0)}[owner.lane]
    elif style < 0.70:
        tx = opp_goal_x - random.uniform(9.0, 17.0) * dir_x
        ty = random.uniform(23.0, 37.0)
    else:
        tx = opp_goal_x - random.uniform(4.0, 9.0) * dir_x
        ty = random.uniform(12.0, 20.0) if owner.y < 30 else random.uniform(40.0, 48.0)

    return clamp(tx, ICE_X_MIN + 3, ICE_X_MAX - 3), clamp(ty, ICE_Y_MIN + 2, ICE_Y_MAX - 2)


def setup_faceoff(
    fx: float, fy: float,
    team_a: Team, team_b: Team,
    unit_a: list[Player], unit_b: list[Player],
    puck: PuckState,
):
    team_a.leaving_skaters.clear()
    team_b.leaving_skaters.clear()

    puck.x, puck.y = fx, fy
    puck.vx = puck.vy = 0.0
    puck.pass_target = None
    puck.is_shot = False
    puck.carrier_target = None
    puck.touch_history.clear()
    puck.pass_cooldown = 1
    puck.steal_cooldown = 2
    puck.shot_cooldown = 3

    def place_team(unit: list[Player], direction: int):
        forwards = [p for p in unit if p.pos == "F"]
        defenders = [p for p in unit if p.pos == "D"]
        f_offsets = [(-2.5 * direction, 0.0), (-5.0 * direction, -11.0), (-5.0 * direction, 11.0), (-8.0 * direction, 4.0)]
        d_offsets = [(-15.0 * direction, -7.0), (-15.0 * direction, 7.0)]

        for idx, p in enumerate(forwards):
            dx, dy = f_offsets[idx % len(f_offsets)]
            p.x = clamp(fx + dx, ICE_X_MIN + 2, ICE_X_MAX - 2)
            p.y = clamp(fy + dy, ICE_Y_MIN + 2, ICE_Y_MAX - 2)
        for idx, p in enumerate(defenders):
            dx, dy = d_offsets[idx % len(d_offsets)]
            p.x = clamp(fx + dx, ICE_X_MIN + 2, ICE_X_MAX - 2)
            p.y = clamp(fy + dy, ICE_Y_MIN + 2, ICE_Y_MAX - 2)

    place_team(unit_a, 1)
    place_team(unit_b, -1)

    team_a.current_goalie.x, team_a.current_goalie.y = (team_a.bench_x, 57.0) if team_a.empty_net else (GOAL_LEFT_X + 1.8, GOAL_Y)
    team_b.current_goalie.x, team_b.current_goalie.y = (team_b.bench_x, 57.0) if team_b.empty_net else (GOAL_RIGHT_X - 1.8, GOAL_Y)

    win_prob_a = 0.50
    if unit_a and unit_b:
        skill_a = sum(p.passing for p in unit_a) / len(unit_a)
        skill_b = sum(p.passing for p in unit_b) / len(unit_b)
        win_prob_a = clamp(0.50 + (skill_a - skill_b) * 0.005, 0.35, 0.65)

    if random.random() < win_prob_a and unit_a:
        winner = unit_a[0]
        puck.owner = winner
        puck.owner_team = 0
        puck.touch_history = [winner]
        puck.carrier_target = pick_carrier_route(winner, 0)
    elif unit_b:
        winner = unit_b[0]
        puck.owner = winner
        puck.owner_team = 1
        puck.touch_history = [winner]
        puck.carrier_target = pick_carrier_route(winner, 1)


def get_tactical_target(
    p: Player, team_idx: int, has_puck: bool, puck: PuckState, is_chaser: bool,
    on_pp: bool, on_pk: bool, closest_opp_dist: float, closest_opp: Player | None
) -> tuple[float, float]:
    direction = 1.0 if team_idx == 0 else -1.0
    opp_goal_x = GOAL_RIGHT_X if team_idx == 0 else GOAL_LEFT_X
    own_goal_x = GOAL_LEFT_X if team_idx == 0 else GOAL_RIGHT_X

    if puck.owner is p:
        if puck.carrier_target is None or dist(p.x, p.y, puck.carrier_target[0], puck.carrier_target[1]) < 4.5:
            puck.carrier_target = pick_carrier_route(p, team_idx)
        tx, ty = puck.carrier_target
        if closest_opp and closest_opp_dist < 8.0:
            dy_away = p.y - closest_opp.y
            ty = clamp(ty + (5.0 if dy_away >= 0 else -5.0), ICE_Y_MIN + 2, ICE_Y_MAX - 2)
        return tx, ty

    if is_chaser:
        return puck.x, puck.y

    in_opp_zone = (team_idx == 0 and puck.x > 76) or (team_idx == 1 and puck.x < 44)
    if on_pp and has_puck and in_opp_zone:
        if p.pos == "F":
            if p.lane == 0:
                return opp_goal_x - 18.0 * direction, 13.5
            elif p.lane == 2:
                return opp_goal_x - 18.0 * direction, 46.5
            else:
                return opp_goal_x - 6.0 * direction, 30.0
        else:
            bx = 80.0 if team_idx == 0 else 40.0
            return bx, (22.0 if p.lane == 0 else 38.0)

    in_own_zone = (team_idx == 0 and puck.x < 44) or (team_idx == 1 and puck.x > 76)
    if on_pk and not has_puck and in_own_zone:
        if p.pos == "F":
            return own_goal_x + 18.0 * direction, (20.0 if p.lane == 0 else 40.0)
        else:
            return own_goal_x + 9.0 * direction, (22.0 if p.lane == 0 else 38.0)

    lane_ys = {0: 14.0, 1: 30.0, 2: 46.0}
    base_y = lane_ys.get(p.lane, 30.0)

    if has_puck:
        if p.pos == "F":
            tx = clamp(puck.x + 14.0 * direction, 20.0, 104.0)
            if team_idx == 1:
                tx = clamp(puck.x - 14.0, 16.0, 100.0)
            ty = base_y + (puck.y - 30.0) * 0.25
            return tx, clamp(ty, 10.0, 50.0)
        else:
            blue_line = 78.0 if team_idx == 0 else 42.0
            tx = clamp(puck.x - 22.0 * direction, 20.0, 79.0) if team_idx == 0 else clamp(puck.x + 22.0, 41.0, 100.0)
            if in_opp_zone:
                tx = blue_line
            ty = 19.0 if p.lane == 0 else 41.0
            return tx, ty
    else:
        if p.pos == "F":
            tx = clamp(puck.x - 14.0 * direction, 18.0, 102.0)
            ty = base_y * 0.65 + puck.y * 0.35
            return tx, clamp(ty, 11.0, 49.0)
        else:
            home_box_x = own_goal_x + 14.0 * direction
            tx = home_box_x * 0.6 + puck.x * 0.4
            tx = clamp(tx, 14.0, 56.0) if team_idx == 0 else clamp(tx, 64.0, 106.0)
            ty = (22.0 if p.lane == 0 else 38.0) * 0.65 + puck.y * 0.35
            return tx, clamp(ty, 16.0, 44.0)


def move_skaters(
    unit_a: list[Player], unit_b: list[Player], puck: PuckState, team_a: Team, team_b: Team
):
    pen_a = team_a.active_penalty_secs > 0
    pen_b = team_b.active_penalty_secs > 0

    chaser_a = min(unit_a, key=lambda p: dist(p.x, p.y, puck.x, puck.y)) if (puck.owner_team != 0 and unit_a) else None
    chaser_b = min(unit_b, key=lambda p: dist(p.x, p.y, puck.x, puck.y)) if (puck.owner_team != 1 and unit_b) else None

    configs = [
        (0, unit_a, unit_b, chaser_a, (not pen_a and pen_b), (pen_a and not pen_b)),
        (1, unit_b, unit_a, chaser_b, (not pen_b and pen_a), (pen_b and not pen_a)),
    ]

    for tid, unit, opp_unit, chaser, on_pp, on_pk in configs:
        has_puck = puck.owner_team == tid
        for p in unit:
            closest_opp = min(opp_unit, key=lambda o: dist(p.x, p.y, o.x, o.y)) if opp_unit else None
            c_dist = dist(p.x, p.y, closest_opp.x, closest_opp.y) if closest_opp else 99.0

            tx, ty = get_tactical_target(p, tid, has_puck, puck, p is chaser, on_pp, on_pk, c_dist, closest_opp)

            rep_x, rep_y = 0.0, 0.0
            for mate in unit:
                if mate is not p:
                    d = dist(p.x, p.y, mate.x, mate.y)
                    if 0.01 < d < 6.0:
                        rep_x += (p.x - mate.x) / d * (6.0 - d) * 0.9
                        rep_y += (p.y - mate.y) / d * (6.0 - d) * 0.9

            vx = (tx - p.x) + rep_x
            vy = (ty - p.y) + rep_y
            mag = math.hypot(vx, vy)
            max_speed = (6.4 + 3.0 * (p.stamina / 100.0)) * (0.93 if puck.owner is p else 1.0)

            if mag > 0.2:
                step = min(max_speed, mag)
                p.x = clamp(p.x + (vx / mag) * step, ICE_X_MIN, ICE_X_MAX)
                p.y = clamp(p.y + (vy / mag) * step, ICE_Y_MIN, ICE_Y_MAX)

    for team in (team_a, team_b):
        still_leaving = []
        for p in team.leaving_skaters:
            bx, by = team.bench_x, 55.5
            d = dist(p.x, p.y, bx, by)
            if d > 3.5:
                step = min(8.5, d)
                p.x += ((bx - p.x) / d) * step
                p.y += ((by - p.y) / d) * step
                still_leaving.append(p)
        team.leaving_skaters = still_leaving

    for team, gx in ((team_a, GOAL_LEFT_X + 1.8), (team_b, GOAL_RIGHT_X - 1.8)):
        g = team.current_goalie
        if team.empty_net:
            g.x, g.y = team.bench_x, 57.0
        else:
            target_gy = clamp(GOAL_Y + (puck.y - GOAL_Y) * 0.22, 26.8, 33.2)
            g.x = gx
            g.y += clamp(target_gy - g.y, -2.5, 2.5)

    for idx, p in enumerate(team_a.penalized_skaters):
        p.x, p.y = 51.0 + idx * 3.0, 3.0
    for idx, p in enumerate(team_b.penalized_skaters):
        p.x, p.y = 66.0 + idx * 3.0, 3.0


def apply_line_change(team: Team, old_unit: list[Player], new_unit: list[Player], puck: PuckState) -> list[Player]:
    if puck.owner is not None and puck.owner in old_unit and puck.owner not in new_unit:
        same_pos = next((p for p in new_unit if p.pos == puck.owner.pos), new_unit[0])
        new_unit = [puck.owner if p is same_pos else p for p in new_unit]

    new_ids = set(p.pid for p in new_unit)
    old_ids = set(p.pid for p in old_unit)

    for p in old_unit:
        if p.pid not in new_ids and p.penalty_timer == 0 and p not in team.leaving_skaters:
            team.leaving_skaters.append(p)

    for p in new_unit:
        if p in team.leaving_skaters:
            team.leaving_skaters.remove(p)
        elif p.pid not in old_ids:
            if p.y < 6.0:
                p.y = 7.5
            else:
                p.x = team.bench_x + random.uniform(-4.5, 4.5)
                p.y = 53.0

    return new_unit


def check_goalie_sub(def_team: Team, att_team: Team, minute: int, events: list[dict]):
    if def_team.active_goalie_idx != 0 or len(def_team.goalies) < 2 or def_team.empty_net:
        return
    g = def_team.current_goalie
    shots_faced = g.saves + g.goals_against
    sv_pct = (g.saves / shots_faced) if shots_faced > 0 else 1.0
    deficit = att_team.score - def_team.score

    if (
        g.goals_against >= 5
        or (deficit >= 2 and g.goals_against >= 4)
        or (deficit >= 2 and g.goals_against >= 3 and sv_pct < 0.82)
    ):
        def_team.active_goalie_idx = 1
        backup = def_team.current_goalie
        backup.x, backup.y = g.x, g.y
        g.x, g.y = def_team.bench_x, 57.0
        events.append({
            "t": None, "minute": minute, "type": "goalie_sub",
            "text": f"🔄 **ЗАМЕНА ВРАТАРЯ ({def_team.name}):** {g.name} уходит ({g.goals_against} проп.), выходит {backup.name}!"
        })


def manage_empty_net(team: Team, opp: Team, minute: int, is_overtime: bool, events: list[dict]):
    if is_overtime or minute < 59:
        return
    deficit = opp.score - team.score
    should_be_empty = 1 <= deficit <= 2
    if should_be_empty and not team.empty_net:
        team.empty_net = True
        events.append({
            "t": None, "minute": minute, "type": "empty_net",
            "text": f"🥅 **ПУСТЫЕ ВОРОТА ({team.name}):** {team.current_goalie.name} уходит на скамейку, выходит 6-й полевой!"
        })
    elif not should_be_empty and team.empty_net:
        team.empty_net = False
        events.append({
            "t": None, "minute": minute, "type": "empty_net",
            "text": f"🧤 **ВОЗВРАТ ВРАТАРЯ ({team.name}):** {team.current_goalie.name} возвращается в ворота."
        })


def simulate_match_2d(team_a: Team, team_b: Team):
    stages = ["1-й период", "2-й период", "3-й период", "Овертайм (3x3)", "Буллиты", "Матч завершён"]
    frames = []
    events = []
    puck = PuckState()

    roster_meta = {}
    for team in (team_a, team_b):
        for p in team.all_skaters + team.goalies:
            roster_meta[p.pid] = {"name": p.name, "team": team.tid, "pos": p.pos}

    def add_event(t_sec: int, minute: int | str, ev_type: str, text: str):
        events.append({"t": t_sec, "minute": minute, "type": ev_type, "text": text})

    def record_frame(t_sec: int, stage_idx: int, unit_a: list[Player], unit_b: list[Player], fx_list: list):
        visible_players = []
        for p in unit_a + unit_b:
            visible_players.append([p.pid, round(p.x, 1), round(p.y, 1), 0])
        for p in team_a.leaving_skaters + team_b.leaving_skaters:
            visible_players.append([p.pid, round(p.x, 1), round(p.y, 1), 2])
        for p in team_a.penalized_skaters + team_b.penalized_skaters:
            visible_players.append([p.pid, round(p.x, 1), round(p.y, 1), 1])

        if not team_a.empty_net:
            ga = team_a.current_goalie
            visible_players.append([ga.pid, round(ga.x, 1), round(ga.y, 1), 0])
        if not team_b.empty_net:
            gb = team_b.current_goalie
            visible_players.append([gb.pid, round(gb.x, 1), round(gb.y, 1), 0])

        owner_pid = puck.owner.pid if puck.owner is not None else 0

        frames.append([
            t_sec,
            stage_idx,
            team_a.score,
            team_b.score,
            team_a.shots,
            team_b.shots,
            team_a.active_penalty_secs,
            team_b.active_penalty_secs,
            1 if team_a.empty_net else 0,
            1 if team_b.empty_net else 0,
            round(puck.x, 1),
            round(puck.y, 1),
            team_a.current_goalie.name if not team_a.empty_net else "Пустые",
            team_b.current_goalie.name if not team_b.empty_net else "Пустые",
            visible_players,
            owner_pid,
            fx_list,
        ])

    def run_segment(start_t: int, end_t: int, stage_idx: int, is_overtime: bool = False) -> bool:
        unit_a: list[Player] = []
        unit_b: list[Player] = []
        shift_a = 0
        shift_b = 0
        need_faceoff = True
        faceoff_pos = (60.0, 30.0)

        for t_sec in range(start_t, end_t):
            minute = (t_sec // 60) + 1
            ev_buf: list[dict] = []
            fx_list: list = []

            if not is_overtime:
                manage_empty_net(team_a, team_b, minute, False, ev_buf)
                manage_empty_net(team_b, team_a, minute, False, ev_buf)
                for e in ev_buf:
                    add_event(t_sec, minute, e["type"], e["text"])
                ev_buf.clear()

            pen_a = team_a.active_penalty_secs > 0
            pen_b = team_b.active_penalty_secs > 0

            def get_counts(my_pen: bool, empty_net: bool) -> tuple[int, int]:
                if is_overtime:
                    return (2, 1) if not my_pen else (1, 1)
                f, d = (2, 2) if my_pen else (3, 2)
                if empty_net:
                    f += 1
                return f, d

            fa, da = get_counts(pen_a, team_a.empty_net)
            fb, db = get_counts(pen_b, team_b.empty_net)

            if need_faceoff:
                unit_a = team_a.pick_on_ice_unit(fa, da, is_special_team=(pen_a or pen_b or team_a.empty_net))
                unit_b = team_b.pick_on_ice_unit(fb, db, is_special_team=(pen_a or pen_b or team_b.empty_net))
                shift_a = 42
                shift_b = 42
                setup_faceoff(faceoff_pos[0], faceoff_pos[1], team_a, team_b, unit_a, unit_b, puck)
                need_faceoff = False
            else:
                safe_change_a = (puck.owner_team != 0) or (puck.x < 74) or (shift_a < -15)
                must_adjust_a = (len(unit_a) != (fa + da)) or any(p.penalty_timer > 0 for p in unit_a)
                if must_adjust_a or (shift_a <= 0 and safe_change_a):
                    cand_a = team_a.pick_on_ice_unit(fa, da, is_special_team=(pen_a or pen_b or team_a.empty_net))
                    unit_a = apply_line_change(team_a, unit_a, cand_a, puck)
                    shift_a = 42

                safe_change_b = (puck.owner_team != 1) or (puck.x > 46) or (shift_b < -15)
                must_adjust_b = (len(unit_b) != (fb + db)) or any(p.penalty_timer > 0 for p in unit_b)
                if must_adjust_b or (shift_b <= 0 and safe_change_b):
                    cand_b = team_b.pick_on_ice_unit(fb, db, is_special_team=(pen_a or pen_b or team_b.empty_net))
                    unit_b = apply_line_change(team_b, unit_b, cand_b, puck)
                    shift_b = 42

            move_skaters(unit_a, unit_b, puck, team_a, team_b)

            if puck.pass_cooldown > 0:
                puck.pass_cooldown -= 1
            if puck.steal_cooldown > 0:
                puck.steal_cooldown -= 1
            if puck.shot_cooldown > 0:
                puck.shot_cooldown -= 1

            if puck.owner is not None:
                owner = puck.owner
                tid = puck.owner_team
                att_team = team_a if tid == 0 else team_b
                def_team = team_b if tid == 0 else team_a
                att_unit = unit_a if tid == 0 else unit_b
                def_unit = unit_b if tid == 0 else unit_a

                puck.x, puck.y = owner.x + (1.6 if tid == 0 else -1.6), owner.y

                closest_def = min(def_unit, key=lambda d: dist(d.x, d.y, owner.x, owner.y)) if def_unit else None
                if closest_def and puck.steal_cooldown == 0 and dist(closest_def.x, closest_def.y, owner.x, owner.y) < 4.5:
                    pen_chance = clamp(0.0075 + (82 - closest_def.discipline * closest_def.eff_factor) * 0.0003, 0.002, 0.018)
                    if def_team.active_penalty_secs == 0 and random.random() < pen_chance:
                        closest_def.penalty_timer = 120
                        closest_def.pim += 2
                        add_event(t_sec, minute, "penalty", f"⏱️ **УДАЛЕНИЕ ({def_team.name}):** {closest_def.name} — 2 мин.")
                        fx_list.append([round(owner.x, 1), round(owner.y, 1), 1])
                        need_faceoff = True
                        faceoff_pos = (96.0 if tid == 0 else 24.0, 16.0 if owner.y < 30 else 44.0)
                    else:
                        steal_prob = clamp(0.14 + (closest_def.defense * closest_def.eff_factor - owner.passing * owner.eff_factor) * 0.0025, 0.05, 0.28)
                        if random.random() < steal_prob:
                            fx_list.append([round(puck.x, 1), round(puck.y, 1), 1])
                            if random.random() < 0.45:
                                puck.owner = None
                                puck.owner_team = None
                                puck.carrier_target = None
                                puck.vx = random.uniform(-6.0, 6.0)
                                puck.vy = random.uniform(-6.0, 6.0)
                                puck.touch_history.clear()
                                puck.steal_cooldown = 2
                            else:
                                puck.owner = closest_def
                                puck.owner_team = 1 - tid
                                puck.touch_history = [closest_def]
                                puck.carrier_target = pick_carrier_route(closest_def, 1 - tid)
                                puck.steal_cooldown = 2
                                puck.pass_cooldown = 1

                if puck.owner is owner and not need_faceoff:
                    opp_goal_x = GOAL_RIGHT_X if tid == 0 else GOAL_LEFT_X
                    d_goal = dist(owner.x, owner.y, opp_goal_x, GOAL_Y)
                    in_opp_zone = (tid == 0 and owner.x > 76) or (tid == 1 and owner.x < 44)
                    on_pp = att_team.active_penalty_secs == 0 and def_team.active_penalty_secs > 0

                    shoot_prob = 0.0
                    if puck.shot_cooldown == 0:
                        if def_team.empty_net and ((tid == 0 and owner.x > 55) or (tid == 1 and owner.x < 65)):
                            shoot_prob = 0.22
                        elif in_opp_zone and d_goal < 34.0:
                            if owner.pos == "F":
                                shoot_prob = 0.065 if d_goal < 20 else 0.045
                            else:
                                shoot_prob = 0.055
                            if att_team.empty_net or on_pp:
                                shoot_prob += 0.035
                        elif in_opp_zone:
                            shoot_prob = 0.02

                    if random.random() < shoot_prob:
                        puck.owner = None
                        puck.carrier_target = None
                        puck.is_shot = True
                        puck.shooter = owner
                        puck.shooting_team = tid
                        puck.shot_origin_dist = d_goal
                        puck.shot_target_x = opp_goal_x
                        puck.shot_target_y = GOAL_Y + random.uniform(-3.2, 3.2)
                        d_shot = dist(puck.x, puck.y, puck.shot_target_x, puck.shot_target_y)
                        speed = 42.0
                        puck.vx = ((puck.shot_target_x - puck.x) / max(1.0, d_shot)) * speed
                        puck.vy = ((puck.shot_target_y - puck.y) / max(1.0, d_shot)) * speed
                        puck.shot_cooldown = 3
                    elif puck.pass_cooldown == 0:
                        mates = [m for m in att_unit if m is not owner]
                        if in_opp_zone:
                            pass_candidates = mates
                            pass_prob = 0.28 if on_pp else 0.20
                        else:
                            pass_candidates = [
                                m for m in mates
                                if (tid == 0 and m.x > owner.x - 6) or (tid == 1 and m.x < owner.x + 6)
                            ]
                            pass_prob = 0.24 if (closest_def and dist(closest_def.x, closest_def.y, owner.x, owner.y) < 9.0) else 0.16

                        if pass_candidates and random.random() < pass_prob:
                            target = random.choice(pass_candidates)
                            puck.owner = None
                            puck.carrier_target = None
                            puck.pass_target = target
                            puck.is_shot = False
                            puck.pass_cooldown = 2

            elif puck.is_shot:
                puck.x += puck.vx
                puck.y += puck.vy
                tid = puck.shooting_team
                att_team = team_a if tid == 0 else team_b
                def_team = team_b if tid == 0 else team_a
                att_unit = unit_a if tid == 0 else unit_b
                def_unit = unit_b if tid == 0 else unit_a
                shooter = puck.shooter

                reached_goal = (tid == 0 and puck.x >= GOAL_RIGHT_X) or (tid == 1 and puck.x <= GOAL_LEFT_X)
                if reached_goal:
                    puck.x = GOAL_RIGHT_X if tid == 0 else GOAL_LEFT_X
                    puck.is_shot = False

                    on_pp = att_team.active_penalty_secs == 0 and def_team.active_penalty_secs > 0
                    on_pk = att_team.active_penalty_secs > 0 and def_team.active_penalty_secs == 0

                    blocker_near = any(dist(d.x, d.y, puck.x, puck.y) < 11.0 for d in def_unit)
                    block_or_miss = 0.36 if blocker_near else 0.22
                    if puck.shot_origin_dist > 28.0:
                        block_or_miss += 0.08
                    if def_team.empty_net:
                        block_or_miss = 0.15

                    if random.random() < block_or_miss:
                        fx_list.append([round(puck.x + (-4.0 if tid == 0 else 4.0), 1), round(puck.y, 1), 2])
                        bounce_dir = -1.0 if tid == 0 else 1.0
                        puck.vx = bounce_dir * random.uniform(4.0, 9.0)
                        puck.vy = random.choice([-1.0, 1.0]) * random.uniform(7.0, 13.0)
                        puck.owner_team = None
                        puck.touch_history.clear()
                        puck.shot_cooldown = 3
                    else:
                        if def_team.empty_net:
                            avg_def = sum(p.defense * p.eff_factor for p in def_unit) / max(1, len(def_unit))
                            goal_prob = clamp(0.68 - (avg_def - 75) * 0.005, 0.48, 0.85)
                            is_goal = random.random() < goal_prob
                            if is_goal:
                                shooter.shots += 1
                                att_team.shots += 1
                        else:
                            shooter.shots += 1
                            att_team.shots += 1
                            avg_pass = sum(p.passing * p.eff_factor for p in att_unit) / max(1, len(att_unit))
                            dist_bonus = 0.025 if puck.shot_origin_dist < 17.0 else (-0.028 if puck.shot_origin_dist > 28.0 else 0.0)
                            goal_prob = clamp(
                                0.088
                                + dist_bonus
                                + (shooter.shooting * shooter.eff_factor - def_team.current_goalie.goalie_skill) * 0.0018
                                + (avg_pass - 78) * 0.0008
                                + (0.04 if on_pp else 0.0)
                                + (0.03 if att_team.empty_net else 0.0),
                                0.025, 0.34
                            )
                            is_goal = random.random() < goal_prob

                        if is_goal:
                            fx_list.append([round(puck.x, 1), round(puck.y, 1), 3])
                            att_team.score += 1
                            shooter.goals += 1
                            if not def_team.empty_net:
                                def_team.current_goalie.goals_against += 1

                            assisters = []
                            for candidate in reversed(puck.touch_history):
                                if candidate is not shooter and candidate not in assisters and candidate in att_team.all_skaters:
                                    assisters.append(candidate)
                                    candidate.assists += 1
                                    if len(assisters) == 2:
                                        break
                            assisters.reverse()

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
                            att_team.scorers.append(f"{shooter.name}{assist_str} {minute}'{tag_str}")

                            add_event(
                                t_sec, minute, "goal",
                                f"🚨 **ГОЛ! {att_team.name}:** {shooter.name}{assist_str}{tag_str} — **{team_a.score}:{team_b.score}**"
                            )

                            if on_pp:
                                for p in def_team.all_skaters:
                                    p.penalty_timer = 0
                                add_event(t_sec, minute, "info", f"⚡ Штраф команды {def_team.name} завершён досрочно.")

                            if is_overtime:
                                record_frame(t_sec, stage_idx, unit_a, unit_b, fx_list)
                                return True

                            check_goalie_sub(def_team, att_team, minute, ev_buf)
                            manage_empty_net(att_team, def_team, minute, False, ev_buf)
                            manage_empty_net(def_team, att_team, minute, False, ev_buf)
                            for e in ev_buf:
                                add_event(t_sec, minute, e["type"], e["text"])
                            ev_buf.clear()

                            need_faceoff = True
                            faceoff_pos = (60.0, 30.0)
                        else:
                            if not def_team.empty_net:
                                def_team.current_goalie.saves += 1
                            if not def_team.empty_net and random.random() < 0.42:
                                need_faceoff = True
                                faceoff_pos = (96.0 if tid == 0 else 24.0, 16.0 if random.random() < 0.5 else 44.0)
                            else:
                                bounce_dir = -1.0 if tid == 0 else 1.0
                                puck.vx = bounce_dir * random.uniform(6.0, 12.0)
                                puck.vy = random.uniform(-10.0, 10.0)
                                puck.owner_team = None
                                puck.touch_history.clear()
                                puck.shot_cooldown = 3

            elif puck.pass_target is not None:
                target = puck.pass_target
                d_to_target = dist(puck.x, puck.y, target.x, target.y)
                pass_speed = 26.0
                if d_to_target <= pass_speed * 0.85:
                    puck.x, puck.y = target.x, target.y
                    puck.owner = target
                    puck.owner_team = 0 if target in team_a.all_skaters else 1
                    puck.pass_target = None
                    puck.touch_history.append(target)
                    puck.touch_history = puck.touch_history[-4:]
                    puck.carrier_target = pick_carrier_route(target, puck.owner_team)
                    puck.pass_cooldown = 1
                else:
                    puck.x += ((target.x - puck.x) / d_to_target) * pass_speed
                    puck.y += ((target.y - puck.y) / d_to_target) * pass_speed
                    opp_unit = unit_b if target in team_a.all_skaters else unit_a
                    interceptor = next((o for o in opp_unit if dist(o.x, o.y, puck.x, puck.y) < 3.0), None)
                    if interceptor and random.random() < 0.35:
                        fx_list.append([round(puck.x, 1), round(puck.y, 1), 1])
                        puck.owner = interceptor
                        puck.owner_team = 1 if target in team_a.all_skaters else 0
                        puck.pass_target = None
                        puck.touch_history = [interceptor]
                        puck.carrier_target = pick_carrier_route(interceptor, puck.owner_team)
            else:
                puck.x = clamp(puck.x + puck.vx, ICE_X_MIN, ICE_X_MAX)
                puck.y = clamp(puck.y + puck.vy, ICE_Y_MIN, ICE_Y_MAX)
                puck.vx *= 0.6
                puck.vy *= 0.6
                closest_all = min(unit_a + unit_b, key=lambda p: dist(p.x, p.y, puck.x, puck.y))
                if dist(closest_all.x, closest_all.y, puck.x, puck.y) < 4.5:
                    puck.owner = closest_all
                    puck.owner_team = 0 if closest_all in unit_a else 1
                    puck.touch_history = [closest_all]
                    puck.carrier_target = pick_carrier_route(closest_all, puck.owner_team)
                    puck.vx = puck.vy = 0.0

            record_frame(t_sec, stage_idx, unit_a, unit_b, fx_list)

            if not team_a.empty_net:
                team_a.current_goalie.toi_sec += 1
            if not team_b.empty_net:
                team_b.current_goalie.toi_sec += 1

            on_ice_ids = set(p.pid for p in unit_a + unit_b)
            for team in (team_a, team_b):
                for p in team.all_skaters:
                    drain = (0.72 if is_overtime else 0.63) if p.pos == "F" else (0.58 if is_overtime else 0.46)
                    rec = 0.21 if p.pos == "F" else 0.23
                    if p.pid in on_ice_ids:
                        p.toi_sec += 1
                        p.stamina = max(15.0, p.stamina - drain)
                    else:
                        p.stamina = min(100.0, p.stamina + rec)
                    if p.penalty_timer > 0:
                        p.penalty_timer -= 1

            shift_a -= 1
            shift_b -= 1

        return False

    for period in range(1, 4):
        run_segment((period - 1) * 1200, period * 1200, period - 1, is_overtime=False)
        end_t = period * 1200 - 1
        add_event(
            end_t, period * 20, "period_end",
            f"🔔 **Конец {period}-го периода:** {team_a.name} {team_a.score}:{team_b.score} {team_b.name}"
        )
        team_a.rest_all(full=True)
        team_b.rest_all(full=True)

    team_a.empty_net = False
    team_b.empty_net = False
    result_note = "Основное время"

    if team_a.score == team_b.score:
        for p in team_a.all_skaters + team_b.all_skaters:
            p.penalty_timer = 0
        add_event(3600, 60, "info", "🔥 **Ничья! Начинается овертайм (5 мин, 3 на 3)**")
        ot_goal = run_segment(3600, 3900, 3, is_overtime=True)
        if ot_goal:
            result_note = "ОТ"
        else:
            result_note = "Б"
            cur_t = 3900
            add_event(cur_t, "Б", "info", "🏒 **Серия послематчевых буллитов!**")
            shooters_a = sorted(team_a.all_skaters, key=lambda p: p.shooting, reverse=True)
            shooters_b = sorted(team_b.all_skaters, key=lambda p: p.shooting, reverse=True)
            ga, gb = 0, 0
            ia, ib = 0, 0

            def run_breakaway(shooter: Player, goalie: Player, tid: int) -> bool:
                nonlocal cur_t
                direction = 1.0 if tid == 0 else -1.0
                target_gx = GOAL_RIGHT_X if tid == 0 else GOAL_LEFT_X
                shooter.x, shooter.y = 60.0, 30.0
                goalie.x, goalie.y = target_gx - 1.8 * direction, 30.0
                puck.x, puck.y = 61.5 if tid == 0 else 58.5, 30.0
                puck.owner = shooter

                prob = clamp(0.32 + (shooter.shooting - goalie.goalie_skill) * 0.004, 0.15, 0.55)
                scored = random.random() < prob

                for step in range(6):
                    shooter.x += direction * 6.5
                    shooter.y = 30.0 + math.sin(step * 1.1) * 3.0
                    puck.x, puck.y = shooter.x + direction * 1.5, shooter.y
                    goalie.y = clamp(30.0 + (puck.y - 30.0) * 0.4, 27.0, 33.0)
                    record_frame(cur_t, 4, [shooter] if tid == 0 else [], [shooter] if tid == 1 else [], [])
                    cur_t += 1

                puck.x, puck.y = target_gx if scored else target_gx - 3.0 * direction, 30.0 + (1.5 if scored else -3.5)
                puck.owner = None
                fx = [[round(puck.x, 1), round(puck.y, 1), 3]] if scored else []
                record_frame(cur_t, 4, [shooter] if tid == 0 else [], [shooter] if tid == 1 else [], fx)
                cur_t += 1
                return scored

            r = 1
            while True:
                for tid, shooter_pool, opp in ((0, shooters_a, team_b), (1, shooters_b, team_a)):
                    sh = shooter_pool[(ia if tid == 0 else ib) % len(shooter_pool)]
                    if tid == 0:
                        ia += 1
                    else:
                        ib += 1
                    scored = run_breakaway(sh, opp.current_goalie, tid)
                    if scored:
                        if tid == 0:
                            ga += 1
                        else:
                            gb += 1
                    icon = "✅ ГОЛ!" if scored else "❌ Сейв!"
                    t_name = team_a.name if tid == 0 else team_b.name
                    add_event(cur_t - 1, f"Б{r}", "shootout", f"Раунд {r} ({t_name}): {sh.name} — {icon} **[{ga}:{gb}]**")

                if r <= 3:
                    rem = 3 - r
                    if ga > gb + rem or gb > ga + rem:
                        break
                    if r == 3 and ga != gb:
                        break
                elif ga != gb:
                    break
                r += 1

            winner = team_a if ga > gb else team_b
            winner.score += 1
            add_event(cur_t, "Б", "goal", f"🏆 **Победа по буллитам:** {winner.name} ({ga}:{gb})!")
            record_frame(cur_t, 5, [], [], [])

    last_t = frames[-1][0]
    add_event(last_t, "ИТОГ", "period_end", f"🏁 **Финальная сирена!** {team_a.name} {team_a.score}:{team_b.score} {team_b.name} ({result_note})")

    return {
        "stages": stages,
        "roster": roster_meta,
        "frames": frames,
        "events": events,
        "team_a": team_a,
        "team_b": team_b,
        "result_note": result_note,
    }


def load_league_data(league: str = "НХЛ + КХЛ") -> dict:
    data: dict = {}
    if league in ("НХЛ", "НХЛ + КХЛ") and TEAMS_FILE.exists():
        with open(TEAMS_FILE, "r", encoding="utf-8") as f:
            data.update(json.load(f))
    if league in ("КХЛ", "НХЛ + КХЛ") and KHL_TEAMS_FILE.exists():
        with open(KHL_TEAMS_FILE, "r", encoding="utf-8") as f:
            data.update(json.load(f))
    return data


def load_free_agents(filepath: Path = FREE_AGENTS_FILE) -> dict:
    if not filepath.exists():
        return {"forwards": [], "defense": [], "goalies": []}
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def get_league_team_names(league: str = "НХЛ + КХЛ") -> list[str]:
    return sorted(load_league_data(league).keys())


def get_team_goalie_labels(team_name: str, league: str = "НХЛ + КХЛ") -> list[str]:
    data = load_league_data(league)
    return [f"{g['name']} ({g['skill']})" for g in data[team_name]["goalies"]]


def get_team_logo(team_name: str, league: str = "НХЛ + КХЛ") -> str:
    return load_league_data(league)[team_name].get("logo", "")


def create_team_from_league(
    team_name: str,
    tid: int,
    start_pid: int,
    starter_idx: int = 0,
    form: int = 0,
    league: str = "НХЛ + КХЛ",
) -> tuple[Team, int]:
    spec = load_league_data(league)[team_name]
    pid = [start_pid]

    def next_id() -> int:
        val = pid[0]
        pid[0] += 1
        return val

    def make_skater(p: dict, pos: str) -> Player:
        return Player(
            next_id(), p["name"], pos,
            int(clamp(p["shooting"] + form, 50, 99)),
            int(clamp(p["passing"] + form, 50, 99)),
            int(clamp(p["defense"] + form, 50, 99)),
            p["discipline"],
            lane=p.get("lane", 1),
        )

    forward_lines = [[make_skater(p, "F") for p in line] for line in spec["forwards"]]
    defense_pairs = [[make_skater(p, "D") for p in pair] for pair in spec["defense"]]

    goalies = [
        Player(next_id(), g["name"], "G", 0, 0, 0, 95, goalie_skill=g["skill"])
        for g in spec["goalies"]
    ]
    if starter_idx == 1 and len(goalies) > 1:
        goalies = [goalies[1], goalies[0]]

    team = Team(
        tid=tid,
        name=team_name,
        short_name=spec["short"],
        color=spec["color"],
        forward_lines=forward_lines,
        defense_pairs=defense_pairs,
        goalies=goalies,
        logo=spec.get("logo", ""),
    )
    return team, pid[0]


def create_match_teams(
    name_a: str,
    name_b: str,
    starter_a_idx: int = 0,
    starter_b_idx: int = 0,
    form_a: int = 0,
    form_b: int = 0,
    league: str = "НХЛ + КХЛ",
) -> tuple[Team, Team]:
    team_a, next_pid = create_team_from_league(name_a, 0, 1, starter_a_idx, form_a, league)
    team_b, _ = create_team_from_league(name_b, 1, next_pid, starter_b_idx, form_b, league)
    return team_a, team_b


def get_full_player_pool(league: str = "НХЛ + КХЛ") -> dict[str, list[dict]]:
    """Собирает единый пул игроков из выбранной лиги и свободных агентов / АХЛ."""
    data = load_league_data(league)
    fa = load_free_agents()
    pool: dict[str, list[dict]] = {"F": [], "D": [], "G": []}
    seen: set[tuple[str, str]] = set()

    for team_name, spec in data.items():
        for line in spec["forwards"]:
            for p in line:
                key = (p["name"], "F")
                if key not in seen:
                    seen.add(key)
                    ovr = round((p["shooting"] + p["passing"] + p["defense"]) / 3)
                    pool["F"].append({**p, "pos": "F", "club": team_name, "ovr": ovr})
        for pair in spec["defense"]:
            for p in pair:
                key = (p["name"], "D")
                if key not in seen:
                    seen.add(key)
                    ovr = round((p["shooting"] + p["passing"] + p["defense"]) / 3)
                    pool["D"].append({**p, "pos": "D", "club": team_name, "ovr": ovr})
        for g in spec["goalies"]:
            key = (g["name"], "G")
            if key not in seen:
                seen.add(key)
                pool["G"].append({**g, "pos": "G", "club": team_name, "ovr": g["skill"]})

    for p in fa.get("forwards", []):
        key = (p["name"], "F")
        if key not in seen:
            seen.add(key)
            ovr = round((p["shooting"] + p["passing"] + p["defense"]) / 3)
            pool["F"].append({**p, "pos": "F", "club": p.get("club", "АХЛ"), "ovr": ovr})
    for p in fa.get("defense", []):
        key = (p["name"], "D")
        if key not in seen:
            seen.add(key)
            ovr = round((p["shooting"] + p["passing"] + p["defense"]) / 3)
            pool["D"].append({**p, "pos": "D", "club": p.get("club", "АХЛ"), "ovr": ovr})
    for g in fa.get("goalies", []):
        key = (g["name"], "G")
        if key not in seen:
            seen.add(key)
            pool["G"].append({**g, "pos": "G", "club": g.get("club", "АХЛ"), "ovr": g["skill"]})

    return pool


def generate_draft_board(league: str = "НХЛ + КХЛ") -> dict:
    """Генерирует непересекающиеся наборы по 5 игроков на каждую позицию и 10 вратарей."""
    pool = get_full_player_pool(league)

    creator_f = next((p for p in pool["F"] if p["name"] == "Илюшкин Александр"), None)
    f_others = [p for p in pool["F"] if p is not creator_f]
    random.shuffle(f_others)
    f_slots = [f_others[i * 5 : (i + 1) * 5] for i in range(12)]
    if creator_f:
        slot_idx = random.randint(0, 5)
        f_slots[slot_idx][-1] = creator_f
        random.shuffle(f_slots[slot_idx])

    creator_d = next((p for p in pool["D"] if p["name"] == "Латышева Эвелина"), None)
    d_others = [p for p in pool["D"] if p is not creator_d]
    random.shuffle(d_others)
    d_slots = [d_others[i * 5 : (i + 1) * 5] for i in range(6)]
    if creator_d:
        slot_idx = random.randint(0, 3)
        d_slots[slot_idx][-1] = creator_d
        random.shuffle(d_slots[slot_idx])

    g_pool = pool["G"].copy()
    random.shuffle(g_pool)
    g_options = g_pool[:10]

    return {
        "forwards": [f_slots[i * 3 : (i + 1) * 3] for i in range(4)],
        "defense": [d_slots[i * 2 : (i + 1) * 2] for i in range(3)],
        "goalies": g_options,
    }


def create_custom_vs_ai_teams(
    franchise_name: str,
    opp_name: str,
    picked_forwards: list[list[dict]],
    picked_defense: list[list[dict]],
    picked_goalies: list[dict],
    form_a: int = 0,
    form_b: int = 0,
    opp_starter_idx: int = 0,
    league: str = "НХЛ + КХЛ",
) -> tuple[Team, Team, list[str]]:
    """Создаёт команду пользователя и команду соперника, заменяя пересекающихся игроков."""
    data = load_league_data(league)
    pool = get_full_player_pool(league)
    spec_a = data[franchise_name]
    pid = [1]

    def next_id() -> int:
        val = pid[0]
        pid[0] += 1
        return val

    def build_skater(p: dict, pos: str, lane: int, form: int) -> Player:
        return Player(
            next_id(), p["name"], pos,
            int(clamp(p["shooting"] + form, 50, 99)),
            int(clamp(p["passing"] + form, 50, 99)),
            int(clamp(p["defense"] + form, 50, 99)),
            p["discipline"], lane=lane,
        )

    f_lines_a = [[build_skater(p, "F", lane_idx, form_a) for lane_idx, p in enumerate(line)] for line in picked_forwards]
    d_pairs_a = [[build_skater(pair[0], "D", 0, form_a), build_skater(pair[1], "D", 2, form_a)] for pair in picked_defense]
    goalies_a = [Player(next_id(), g["name"], "G", 0, 0, 0, 95, goalie_skill=g["skill"]) for g in picked_goalies]

    team_a = Team(
        tid=0,
        name=franchise_name,
        short_name=spec_a["short"],
        color=spec_a["color"],
        forward_lines=f_lines_a,
        defense_pairs=d_pairs_a,
        goalies=goalies_a,
        logo=spec_a.get("logo", ""),
    )

    user_names = {p.name for p in team_a.all_skaters + team_a.goalies}
    team_b, next_pid = create_team_from_league(opp_name, 1, pid[0], opp_starter_idx, form_b, league)
    pid[0] = next_pid
    used_names = user_names | {p.name for p in team_b.all_skaters + team_b.goalies}

    creator_names = {"Илюшкин Александр", "Латышева Эвелина"}
    replacements: list[str] = []

    def find_replacement(pos: str, target_ovr: int) -> dict:
        candidates = [
            c for c in pool[pos]
            if c["name"] not in used_names and c["name"] not in creator_names
        ]
        candidates.sort(key=lambda c: abs(c["ovr"] - target_ovr))
        choice = random.choice(candidates[:5]) if len(candidates) >= 5 else candidates[0]
        used_names.add(choice["name"])
        return choice

    for line in team_b.forward_lines:
        for idx, p in enumerate(line):
            if p.name in user_names:
                old_ovr = round((p.shooting + p.passing + p.defense) / 3)
                rep = find_replacement("F", old_ovr)
                replacements.append(f"{p.name} → {rep['name']} ({rep['club']})")
                line[idx] = build_skater(rep, "F", p.lane, form_b)

    for pair in team_b.defense_pairs:
        for idx, p in enumerate(pair):
            if p.name in user_names:
                old_ovr = round((p.shooting + p.passing + p.defense) / 3)
                rep = find_replacement("D", old_ovr)
                replacements.append(f"{p.name} → {rep['name']} ({rep['club']})")
                pair[idx] = build_skater(rep, "D", p.lane, form_b)

    for idx, g in enumerate(team_b.goalies):
        if g.name in user_names:
            rep = find_replacement("G", g.goalie_skill)
            replacements.append(f"{g.name} → {rep['name']} ({rep['club']})")
            team_b.goalies[idx] = Player(next_id(), rep["name"], "G", 0, 0, 0, 95, goalie_skill=rep["skill"])

    return team_a, team_b, replacements