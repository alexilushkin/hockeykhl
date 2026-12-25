import time
import streamlit as st
from hockey_engine import Team, create_default_teams, play_match_generator

st.set_page_config(page_title="Хоккейный симулятор", page_icon="🏒", layout="wide")


def get_team_badges(team: Team, opp: Team) -> str:
    badges = []
    if team.active_penalty_mins == 0 and opp.active_penalty_mins > 0:
        badges.append("🔥 Большинство")
    elif team.active_penalty_mins > 0 and opp.active_penalty_mins == 0:
        badges.append("🛡️ Меньшинство")
    elif team.active_penalty_mins > 0 and opp.active_penalty_mins > 0:
        badges.append("⚔️ 4 на 4")

    if team.empty_net:
        badges.append("🥅 Пустые ворота (6 полевых)")
    else:
        badges.append(f"🧤 {team.current_goalie.name}")
    return " • ".join(badges)


def render_scoreboard(team_a: Team, team_b: Team, stage: str, minute: int, result_note: str):
    c1, c2, c3 = st.columns([2, 1.5, 2])
    with c1:
        st.markdown(f"<h3 style='text-align: right; margin-bottom:0;'>{team_a.name}</h3>", unsafe_allow_html=True)
        st.markdown(
            f"<p style='text-align: right; color: gray; margin-top:4px;'>Броски: {team_a.shots} | {get_team_badges(team_a, team_b)}</p>",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"<h1 style='text-align: center; margin: 0;'>{team_a.score} : {team_b.score}</h1>",
            unsafe_allow_html=True,
        )
        status_text = f"{stage} ({minute}')" if stage != "Матч завершён" else f"Итог ({result_note})"
        st.markdown(
            f"<p style='text-align: center; font-weight: bold; color: #ff4b4b; margin: 0;'>{status_text}</p>",
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(f"<h3 style='text-align: left; margin-bottom:0;'>{team_b.name}</h3>", unsafe_allow_html=True)
        st.markdown(
            f"<p style='text-align: left; color: gray; margin-top:4px;'>Броски: {team_b.shots} | {get_team_badges(team_b, team_a)}</p>",
            unsafe_allow_html=True,
        )


def render_team_box_score(team: Team):
    st.subheader(team.name)
    skaters = sorted(team.all_skaters, key=lambda p: (p.points, p.goals, p.shots), reverse=True)
    rows = []
    for p in skaters:
        pm = f"+{p.plus_minus}" if p.plus_minus > 0 else str(p.plus_minus)
        rows.append({
            "Игрок": p.name,
            "Поз": p.pos,
            "Г": p.goals,
            "П": p.assists,
            "О": p.points,
            "+/-": pm,
            "Бр": p.shots,
            "Штр": p.pim,
            "TOI": f"{p.toi}'",
        })
    st.dataframe(rows, hide_index=True, width="stretch")

    goalie_rows = []
    for idx, g in enumerate(team.goalies):
        total = g.saves + g.goals_against
        sv_pct = f"{(g.saves / total * 100):.1f}%" if total > 0 else ("100.0%" if g.toi > 0 else "—")
        goalie_rows.append({
            "Вратарь": g.name,
            "Статус": "Старт" if idx == 0 else "Запас",
            "TOI": f"{g.toi}'" if g.toi > 0 else "Не играл",
            "Сейвы": g.saves,
            "Проп": g.goals_against,
            "% ОБ": sv_pct,
        })
    st.dataframe(goalie_rows, hide_index=True, width="stretch")


# --- Боковая панель настроек ---
st.sidebar.header("⚙️ Настройки матча")

delay = st.sidebar.slider(
    "Скорость трансляции (сек / минута)",
    min_value=0.0,
    max_value=0.35,
    value=0.05,
    step=0.01,
    help="Поставьте 0.0 для мгновенного расчёта матча",
)

st.sidebar.divider()
st.sidebar.subheader("Красные Звёзды")
starter_a = st.sidebar.selectbox("Стартовый вратарь (КЗ)", ["Василевский (87)", "Бобровский (84)"])
form_a = st.sidebar.slider("Форма игроков (КЗ)", -5, 5, 0)

st.sidebar.subheader("Северные Медведи")
starter_b = st.sidebar.selectbox("Стартовый вратарь (СМ)", ["Шестёркин (87)", "Оттинджер (83)"])
form_b = st.sidebar.slider("Форма игроков (СМ)", -5, 5, 0)

# --- Основной экран ---
st.title("🏒 Симулятор хоккейного матча")

start_btn = st.button("▶ Начать новый матч", type="primary", width="stretch")

if start_btn:
    idx_a = 0 if "Василевский" in starter_a else 1
    idx_b = 0 if "Шестёркин" in starter_b else 1
    team_a, team_b = create_default_teams(idx_a, idx_b, form_a, form_b)

    scoreboard_ph = st.empty()
    progress_ph = st.progress(0)
    st.subheader("📡 Прямая текстовая трансляция")
    log_ph = st.empty()

    all_events: list[dict] = []
    final_state = {}

    for state in play_match_generator(team_a, team_b):
        all_events.extend(state["events"])
        final_state = state

        with scoreboard_ph.container():
            render_scoreboard(team_a, team_b, state["stage"], state["minute"], state["result_note"])

        progress_val = min(1.0, state["minute"] / 60.0)
        progress_ph.progress(progress_val)

        with log_ph.container():
            with st.container(height=360):
                for ev in reversed(all_events):
                    m = ev["minute"]
                    prefix = f"`[{m:02d}']`" if isinstance(m, int) else f"`[{m}]`"
                    st.markdown(f"{prefix} {ev['text']}")

        if delay > 0 and not state["finished"]:
            time.sleep(delay)

    # Сохраняем результат в session_state, чтобы при переключении вкладок ничего не сбросилось
    st.session_state["match_result"] = {
        "team_a": team_a,
        "team_b": team_b,
        "events": all_events,
        "stage": final_state["stage"],
        "minute": final_state["minute"],
        "result_note": final_state["result_note"],
    }
    st.rerun()

# Отображение сохранённого результата после завершения матча
elif "match_result" in st.session_state:
    res = st.session_state["match_result"]
    team_a: Team = res["team_a"]
    team_b: Team = res["team_b"]

    render_scoreboard(team_a, team_b, res["stage"], res["minute"], res["result_note"])
    st.divider()

    tab_stats, tab_goals, tab_log = st.tabs(["📊 Статистика игроков", "🚨 Авторы шайб", "📝 Полная хронология"])

    with tab_stats:
        col1, col2 = st.columns(2)
        with col1:
            render_team_box_score(team_a)
        with col2:
            render_team_box_score(team_b)

    with tab_goals:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader(f"Шайбы: {team_a.name}")
            if team_a.scorers:
                for s in team_a.scorers:
                    st.write(f"• {s}")
            else:
                st.caption("Шайб не заброшено")
        with c2:
            st.subheader(f"Шайбы: {team_b.name}")
            if team_b.scorers:
                for s in team_b.scorers:
                    st.write(f"• {s}")
            else:
                st.caption("Шайб не заброшено")

    with tab_log:
        filter_mode = st.radio(
            "Фильтр событий:",
            ["Все события", "Только голы", "Голы, удаления и замены вратарей"],
            horizontal=True,
        )
        allowed_types = {
            "Все события": None,
            "Только голы": {"goal"},
            "Голы, удаления и замены вратарей": {"goal", "penalty", "goalie_sub", "empty_net"},
        }[filter_mode]

        with st.container(height=420):
            for ev in res["events"]:
                if allowed_types is None or ev["type"] in allowed_types:
                    m = ev["minute"]
                    prefix = f"`[{m:02d}']`" if isinstance(m, int) else f"`[{m}]`"
                    st.markdown(f"{prefix} {ev['text']}")
else:
    st.info("Настрой параметры в меню слева и нажми **«▶ Начать новый матч»**!")