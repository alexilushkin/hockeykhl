import json
import streamlit as st
from hockey_engine import (
    Team,
    create_custom_vs_ai_teams,
    create_match_teams,
    create_team_from_league,
    generate_draft_board,
    get_league_team_names,
    get_team_goalie_labels,
    get_team_logo,
    simulate_match_2d,
)

st.set_page_config(page_title="2D Хоккейная Лига", page_icon="🏒", layout="wide")


def format_toi(seconds: int) -> str:
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def format_skater_option(p: dict) -> str:
    ovr = round((p["shooting"] + p["passing"] + p["defense"]) / 3)
    prefix = "⭐ " if "Создатель" in p.get("club", "") else ""
    return f"{prefix}{p['name']} — {p['club']} (Овр:{ovr} | Б:{p['shooting']} П:{p['passing']} З:{p['defense']})"


def format_goalie_option(g: dict) -> str:
    return f"{g['name']} — {g['club']} (Рейт: {g['skill']})"


def reroll_draft_callback():
    """Callback для кнопки пересдачи: обновляет пул до перерисовки страницы."""
    league = st.session_state.get("league_selector", "НХЛ + КХЛ")
    st.session_state["draft_board"] = generate_draft_board(league)
    st.session_state["draft_version"] = st.session_state.get("draft_version", 0) + 1
    st.session_state["keep_draft_open"] = True
    st.session_state["just_rerolled"] = True
    for k in list(st.session_state.keys()):
        if k.startswith(("df_", "dd_", "dg_")):
            del st.session_state[k]


def render_team_header(team: Team):
    st.markdown(
        f"""
        <div style="display:flex; align-items:center; gap:10px; margin-bottom:8px;">
          <img src="{team.logo}" width="36" height="36"
               style="background:#ffffff; border-radius:8px; padding:2px; object-fit:contain;" />
          <h3 style="margin:0;">{team.name} ({team.short_name})</h3>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_team_box_score(team: Team):
    render_team_header(team)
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
            "TOI": format_toi(p.toi_sec),
        })
    st.dataframe(rows, hide_index=True, width="stretch")

    goalie_rows = []
    for idx, g in enumerate(team.goalies):
        total = g.saves + g.goals_against
        sv_pct = f"{(g.saves / total * 100):.1f}%" if total > 0 else ("100.0%" if g.toi_sec > 0 else "—")
        goalie_rows.append({
            "Вратарь": g.name,
            "Статус": "Старт" if idx == 0 else "Запас",
            "TOI": format_toi(g.toi_sec) if g.toi_sec > 0 else "Не играл",
            "Сейвы": g.saves,
            "Проп": g.goals_against,
            "% ОБ": sv_pct,
        })
    st.dataframe(goalie_rows, hide_index=True, width="stretch")


def render_rink_player(replay: dict):
    ta: Team = replay["team_a"]
    tb: Team = replay["team_b"]

    payload = {
        "stages": replay["stages"],
        "roster": replay["roster"],
        "frames": replay["frames"],
        "events": replay["events"],
        "teamA": ta.name,
        "teamB": tb.name,
        "shortA": ta.short_name,
        "shortB": tb.short_name,
        "colorA": ta.color,
        "colorB": tb.color,
        "logoA": ta.logo,
        "logoB": tb.logo,
    }
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8" />
    <style>
      body {{
        margin: 0;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        color: #f8fafc;
        background: transparent;
      }}
      .arena {{
        background: #0f172a;
        border: 1px solid #1e293b;
        border-radius: 14px;
        padding: 14px 16px;
        box-shadow: 0 10px 25px rgba(0,0,0,0.35);
      }}
      .scoreboard {{
        display: grid;
        grid-template-columns: 1fr auto 1fr;
        align-items: center;
        gap: 14px;
        margin-bottom: 10px;
      }}
      .team-side {{ display: flex; align-items: center; gap: 12px; }}
      .team-side.left {{ justify-content: flex-end; text-align: right; }}
      .team-side.right {{ justify-content: flex-start; text-align: left; }}
      .team-logo {{
        width: 48px; height: 48px;
        background: rgba(255, 255, 255, 0.94);
        border-radius: 10px; padding: 4px; object-fit: contain; flex-shrink: 0;
      }}
      .team-name {{ font-size: 18px; font-weight: 700; }}
      .away-badge {{
        display: inline-block; font-size: 10px; font-weight: 700;
        padding: 1px 6px; border-radius: 4px; background: #ffffff;
        vertical-align: middle; margin-left: 6px;
      }}
      .team-meta {{ font-size: 12px; color: #94a3b8; margin-top: 2px; }}
      .score-box {{
        background: #020617; border: 1px solid #334155; border-radius: 10px;
        padding: 6px 20px; text-align: center; min-width: 170px;
      }}
      .score-num {{ font-size: 28px; font-weight: 800; letter-spacing: 2px; }}
      .clock-txt {{ font-size: 12px; font-weight: 700; color: #fbbf24; margin-top: 2px; }}
      .pp-banner {{
        display: inline-block; margin-top: 4px; padding: 2px 8px; border-radius: 4px;
        font-size: 11px; font-weight: 800; color: #fff; animation: pulse 1.1s infinite;
      }}
      @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.65; }} }}
      .canvas-wrap {{ display: flex; justify-content: center; }}
      canvas {{ width: 100%; max-width: 900px; height: auto; border-radius: 12px; display: block; }}
      .controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 10px; }}
      button {{
        background: #1e293b; color: #f8fafc; border: 1px solid #334155;
        border-radius: 6px; padding: 6px 12px; font-size: 13px; font-weight: 600; cursor: pointer;
      }}
      button:hover {{ background: #334155; }}
      button.active {{ background: #ef4444; border-color: #ef4444; }}
      input[type=range] {{ flex: 1; min-width: 180px; accent-color: #ef4444; }}
      .ticker {{
        margin-top: 10px; background: #020617; border: 1px solid #1e293b;
        border-radius: 8px; padding: 8px 12px; height: 110px; overflow-y: auto;
        font-size: 13px; line-height: 1.45;
      }}
      .ev-row {{ margin-bottom: 3px; }}
      .ev-goal {{ color: #fca5a5; font-weight: 700; }}
      .ev-pen {{ color: #fcd34d; }}
      .ev-time {{ color: #64748b; margin-right: 6px; font-family: monospace; }}
    </style>
    </head>
    <body>
    <div class="arena">
      <div class="scoreboard">
        <div class="team-side left">
          <div>
            <div class="team-name" id="nameA"></div>
            <div class="team-meta" id="metaA"></div>
          </div>
          <img id="logoA" class="team-logo" alt="A" />
        </div>
        <div class="score-box">
          <div class="score-num" id="scoreNum">0 : 0</div>
          <div class="clock-txt" id="clockTxt">1-й период • 00:00</div>
          <div id="ppBannerWrap"></div>
        </div>
        <div class="team-side right">
          <img id="logoB" class="team-logo" alt="B" />
          <div>
            <div class="team-name" id="nameB"></div>
            <div class="team-meta" id="metaB"></div>
          </div>
        </div>
      </div>

      <div class="canvas-wrap"><canvas id="rink" width="900" height="450"></canvas></div>

      <div class="controls">
        <button id="playBtn">⏸ Пауза</button>
        <button id="restartBtn">⏮ Сначала</button>
        <button class="spd" data-spd="5">5x</button>
        <button class="spd active" data-spd="20">20x</button>
        <button class="spd" data-spd="45">45x</button>
        <button class="spd" data-spd="90">90x</button>
        <input type="range" id="scrubber" min="0" max="1" value="0" step="1" />
      </div>

      <div class="ticker" id="ticker"></div>
    </div>

    <script>
      const DATA = {data_json};
      const frames = DATA.frames, roster = DATA.roster, stages = DATA.stages, events = DATA.events;

      function hexToRgba(hex, alpha) {{
        const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
        return `rgba(${{r}}, ${{g}}, ${{b}}, ${{alpha}})`;
      }}

      const elNameA = document.getElementById("nameA");
      const elNameB = document.getElementById("nameB");
      elNameA.textContent = DATA.teamA;
      elNameA.style.color = DATA.colorA;
      elNameB.innerHTML = `${{DATA.teamB}}<span class="away-badge" style="color:${{DATA.colorB}}; border: 2px solid ${{DATA.colorB}};">ВЫЕЗД</span>`;
      elNameB.style.color = "#f8fafc";
      document.getElementById("logoA").src = DATA.logoA;
      document.getElementById("logoB").src = DATA.logoB;

      const canvas = document.getElementById("rink"), ctx = canvas.getContext("2d"), SCALE = 7.5;
      const scrubber = document.getElementById("scrubber");
      scrubber.max = Math.max(0, frames.length - 1);

      let playhead = 0, playing = true, speedFps = 20, lastTime = null, lastTickerIdx = -1, lastProcessedFrame = -1, activeFx = [];

      document.getElementById("playBtn").onclick = () => {{
        playing = !playing;
        document.getElementById("playBtn").textContent = playing ? "⏸ Пауза" : "▶ Играть";
      }};
      document.getElementById("restartBtn").onclick = () => {{
        playhead = 0; activeFx = []; lastProcessedFrame = -1; playing = true;
        document.getElementById("playBtn").textContent = "⏸ Пауза";
      }};
      document.querySelectorAll(".spd").forEach(btn => {{
        btn.onclick = () => {{
          document.querySelectorAll(".spd").forEach(b => b.classList.remove("active"));
          btn.classList.add("active");
          speedFps = Number(btn.dataset.spd);
        }};
      }});
      scrubber.oninput = () => {{ playhead = Number(scrubber.value); activeFx = []; lastProcessedFrame = Math.floor(playhead); }};

      function sx(x) {{ return x * SCALE; }}
      function sy(y) {{ return y * SCALE; }}
      function fmtSec(sec) {{ return `${{String(Math.floor(sec/60)).padStart(2,"0")}}:${{String(sec%60).padStart(2,"0")}}`; }}

      function drawRink(penA, penB) {{
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        ctx.fillStyle = "#0b1324"; ctx.fillRect(0, 0, 900, 450);

        ctx.fillStyle = penA > 0 ? hexToRgba(DATA.colorA, 0.30) : "#1e293b";
        ctx.fillRect(sx(48), sy(0.8), sx(10), sy(4.5));
        ctx.fillStyle = penB > 0 ? hexToRgba(DATA.colorB, 0.30) : "#1e293b";
        ctx.fillRect(sx(62), sy(0.8), sx(10), sy(4.5));

        ctx.font = "bold 10px sans-serif"; ctx.textAlign = "center";
        ctx.fillStyle = penA > 0 ? "#fde047" : "#94a3b8";
        ctx.fillText(penA > 0 ? `ШТРАФ ${{fmtSec(penA)}}` : `ШТРАФ ${{DATA.shortA}}`, sx(53), sy(2.1));
        ctx.fillStyle = penB > 0 ? "#fde047" : "#94a3b8";
        ctx.fillText(penB > 0 ? `ШТРАФ ${{fmtSec(penB)}}` : `ШТРАФ ${{DATA.shortB}}`, sx(67), sy(2.1));

        ctx.fillStyle = "#1e293b";
        ctx.fillRect(sx(30), sy(54.8), sx(24), sy(4.4));
        ctx.fillRect(sx(66), sy(54.8), sx(24), sy(4.4));
        ctx.fillStyle = "#94a3b8";
        ctx.fillText(`СКАМЕЙКА ${{DATA.shortA}}`, sx(42), sy(58.5));
        ctx.fillText(`СКАМЕЙКА ${{DATA.shortB}}`, sx(78), sy(58.5));

        ctx.save();
        ctx.beginPath(); ctx.roundRect(sx(1), sy(6), sx(118), sy(48), 55);
        ctx.fillStyle = "#eef6fc"; ctx.fill();
        ctx.lineWidth = 3; ctx.strokeStyle = "#334155"; ctx.stroke();
        ctx.clip();

        if (penA === 0 && penB > 0) {{
          ctx.fillStyle = hexToRgba(DATA.colorA, 0.09); ctx.fillRect(sx(78), sy(6), sx(41), sy(48));
          ctx.fillStyle = hexToRgba(DATA.colorA, 0.65); ctx.font = "bold 14px sans-serif";
          ctx.fillText(`БОЛЬШИНСТВО ${{DATA.shortA}} (5×4)`, sx(95), sy(9.2));
        }} else if (penB === 0 && penA > 0) {{
          ctx.fillStyle = hexToRgba(DATA.colorB, 0.09); ctx.fillRect(sx(1), sy(6), sx(41), sy(48));
          ctx.fillStyle = hexToRgba(DATA.colorB, 0.65); ctx.font = "bold 14px sans-serif";
          ctx.fillText(`БОЛЬШИНСТВО ${{DATA.shortB}} (5×4)`, sx(25), sy(9.2));
        }}

        ctx.strokeStyle = "rgba(220, 38, 38, 0.7)"; ctx.lineWidth = 2;
        [8, 112].forEach(gx => {{ ctx.beginPath(); ctx.moveTo(sx(gx), sy(6)); ctx.lineTo(sx(gx), sy(54)); ctx.stroke(); }});
        ctx.strokeStyle = "rgba(37, 99, 235, 0.75)"; ctx.lineWidth = 4;
        [42, 78].forEach(bx => {{ ctx.beginPath(); ctx.moveTo(sx(bx), sy(6)); ctx.lineTo(sx(bx), sy(54)); ctx.stroke(); }});
        ctx.strokeStyle = "rgba(220, 38, 38, 0.85)"; ctx.lineWidth = 4;
        ctx.beginPath(); ctx.moveTo(sx(60), sy(6)); ctx.lineTo(sx(60), sy(54)); ctx.stroke();

        ctx.strokeStyle = "rgba(37, 99, 235, 0.65)"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(sx(60), sy(30), sx(8), 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = "#2563eb"; ctx.beginPath(); ctx.arc(sx(60), sy(30), 4, 0, Math.PI * 2); ctx.fill();

        ctx.strokeStyle = "rgba(220, 38, 38, 0.5)"; ctx.lineWidth = 1.5;
        [[24, 16], [24, 44], [96, 16], [96, 44]].forEach(([cx, cy]) => {{
          ctx.beginPath(); ctx.arc(sx(cx), sy(cy), sx(7), 0, Math.PI * 2); ctx.stroke();
          ctx.fillStyle = "#dc2626"; ctx.beginPath(); ctx.arc(sx(cx), sy(cy), 3, 0, Math.PI * 2); ctx.fill();
        }});

        ctx.fillStyle = "rgba(59, 130, 246, 0.3)"; ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(sx(8), sy(30), sx(4), -Math.PI/2, Math.PI/2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(sx(112), sy(30), sx(4), Math.PI/2, -Math.PI/2); ctx.fill(); ctx.stroke();

        ctx.fillStyle = "rgba(220, 38, 38, 0.2)"; ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 2;
        ctx.fillRect(sx(5.5), sy(26.5), sx(2.5), sy(7)); ctx.strokeRect(sx(5.5), sy(26.5), sx(2.5), sy(7));
        ctx.fillRect(sx(112), sy(26.5), sx(2.5), sy(7)); ctx.strokeRect(sx(112), sy(26.5), sx(2.5), sy(7));
        ctx.restore();
      }}

      function formatClock(tSec, stageIdx) {{
        if (stageIdx === 4) return "Буллиты";
        if (stageIdx === 5) return "Матч завершён";
        return `${{stages[stageIdx]}} • ${{fmtSec(tSec)}}`;
      }}

      function updateTicker(tSec) {{
        const htmlRows = [];
        for (let i = events.length - 1; i >= 0; i--) {{
          const ev = events[i];
          if (ev.t <= tSec) {{
            const cls = ev.type === "goal" ? "ev-goal" : (ev.type === "penalty" ? "ev-pen" : "");
            const mStr = typeof ev.minute === "number" ? `[${{String(ev.minute).padStart(2, "0")}}']` : `[${{ev.minute}}]`;
            htmlRows.push(`<div class="ev-row ${{cls}}"><span class="ev-time">${{mStr}}</span>${{ev.text.replace(/\\*\\*/g, "")}}</div>`);
          }}
        }}
        document.getElementById("ticker").innerHTML = htmlRows.join("") || "<span style='color:#64748b'>Матч начинается...</span>";
      }}

      function render(now) {{
        if (!frames || frames.length === 0) return;
        if (lastTime === null) lastTime = now;
        const dt = Math.max(0, Math.min(0.1, (now - lastTime) / 1000));
        lastTime = now;

        if (playing) {{
          playhead += dt * speedFps;
          if (playhead >= frames.length - 1) {{
            playhead = frames.length - 1; playing = false;
            document.getElementById("playBtn").textContent = "▶ Играть";
          }}
          scrubber.value = Math.floor(playhead);
        }}

        const idx0 = Math.max(0, Math.min(frames.length - 1, Math.floor(playhead)));
        const idx1 = Math.min(frames.length - 1, idx0 + 1);
        const alpha = Math.max(0, playhead - idx0);
        const f0 = frames[idx0], f1 = frames[idx1], ownerPid = f0[15];

        if (idx0 !== lastProcessedFrame) {{
          lastProcessedFrame = idx0;
          for (const fx of (f0[16] || [])) activeFx.push({{ x: fx[0], y: fx[1], kind: fx[2], life: 1.0 }});
        }}

        drawRink(f0[6], f0[7]);

        activeFx = activeFx.filter(fx => fx.life > 0);
        for (const fx of activeFx) {{
          const r = (1.0 - fx.life) * (fx.kind === 3 ? 38 : 20) + 6;
          ctx.beginPath(); ctx.arc(sx(fx.x), sy(fx.y), r, 0, Math.PI * 2);
          ctx.lineWidth = fx.kind === 3 ? 4 : 2.5;
          ctx.strokeStyle = fx.kind === 1 ? `rgba(234,179,8,${{fx.life}})` : (fx.kind === 2 ? `rgba(56,189,248,${{fx.life}})` : `rgba(239,68,68,${{fx.life}})`);
          ctx.stroke();
          fx.life -= dt * 2.4;
        }}

        let px = f0[10], py = f0[11];
        if (Math.hypot(f1[10] - px, f1[11] - py) < 35) {{ px += (f1[10] - px) * alpha; py += (f1[11] - py) * alpha; }}

        const nextMap = new Map();
        for (const p of f1[14]) nextMap.set(p[0], p);

        for (const p0 of f0[14]) {{
          const pid = p0[0], status = p0[3], meta = roster[pid];
          if (!meta) continue;

          let x = p0[1], y = p0[2];
          const p1 = nextMap.get(pid);
          if (p1 && Math.hypot(p1[1] - x, p1[2] - y) < 22) {{ x += (p1[1] - x) * alpha; y += (p1[2] - y) * alpha; }}

          const isHome = meta.team === 0, radius = meta.pos === "G" ? 11 : 9.5, isOwner = pid === ownerPid;
          ctx.save();
          if (status === 2) ctx.globalAlpha = 0.55;

          if (isOwner) {{
            ctx.beginPath(); ctx.arc(sx(x), sy(y), radius + 5, 0, Math.PI * 2);
            ctx.strokeStyle = "#f59e0b"; ctx.lineWidth = 3; ctx.stroke();
          }}
          if (meta.pos !== "G" && status === 0) {{
            const ang = isOwner ? (isHome ? 0 : Math.PI) : Math.atan2(py - y, px - x);
            ctx.beginPath(); ctx.moveTo(sx(x), sy(y));
            ctx.lineTo(sx(x) + Math.cos(ang) * 14, sy(y) + Math.sin(ang) * 14);
            ctx.strokeStyle = "#334155"; ctx.lineWidth = 2; ctx.stroke();
          }}

          ctx.beginPath(); ctx.arc(sx(x), sy(y), radius, 0, Math.PI * 2);
          if (isHome) {{
            ctx.fillStyle = DATA.colorA; ctx.fill();
            ctx.lineWidth = meta.pos === "G" ? 2.5 : 1.5;
            ctx.strokeStyle = meta.pos === "G" ? "#f59e0b" : "#ffffff"; ctx.stroke();
          }} else {{
            ctx.fillStyle = "#ffffff"; ctx.fill();
            ctx.lineWidth = 3.2; ctx.strokeStyle = DATA.colorB; ctx.stroke();
            if (meta.pos === "G") {{
              ctx.beginPath(); ctx.arc(sx(x), sy(y), radius + 2.5, 0, Math.PI * 2);
              ctx.lineWidth = 1.5; ctx.strokeStyle = "#f59e0b"; ctx.stroke();
            }}
          }}

          ctx.fillStyle = status === 1 ? "#f8fafc" : "#0f172a";
          ctx.font = "bold 10px sans-serif"; ctx.textAlign = "center";
          ctx.fillText(meta.name, sx(x), sy(y) - 13);
          ctx.fillStyle = isHome ? "#ffffff" : DATA.colorB;
          ctx.font = "bold 9px sans-serif";
          ctx.fillText(meta.pos, sx(x), sy(y) + 3);
          ctx.restore();
        }}

        ctx.beginPath(); ctx.arc(sx(px), sy(py), 5, 0, Math.PI * 2);
        ctx.fillStyle = "#020617"; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = "#facc15"; ctx.stroke();

        document.getElementById("scoreNum").textContent = `${{f0[2]}} : ${{f0[3]}}`;
        document.getElementById("clockTxt").textContent = formatClock(f0[0], f0[1]);

        const ppWrap = document.getElementById("ppBannerWrap");
        if (f0[6] === 0 && f0[7] > 0) {{
          ppWrap.innerHTML = `<span class="pp-banner" style="background:${{DATA.colorA}}">🔥 БОЛЬШИНСТВО ${{DATA.shortA}} • 5×4 (${{fmtSec(f0[7])}})</span>`;
        }} else if (f0[7] === 0 && f0[6] > 0) {{
          ppWrap.innerHTML = `<span class="pp-banner" style="background:${{DATA.colorB}}">🔥 БОЛЬШИНСТВО ${{DATA.shortB}} • 5×4 (${{fmtSec(f0[6])}})</span>`;
        }} else {{
          ppWrap.innerHTML = "";
        }}

        const metaA = [`Броски: ${{f0[4]}}`, `🧤 ${{f0[12]}}`];
        if (f0[8] === 1) metaA.push("🥅 6 полевых");
        document.getElementById("metaA").textContent = metaA.join(" • ");

        const metaB = [`Броски: ${{f0[5]}}`, `🧤 ${{f0[13]}}`];
        if (f0[9] === 1) metaB.push("🥅 6 полевых");
        document.getElementById("metaB").textContent = metaB.join(" • ");

        if (idx0 !== lastTickerIdx) {{ lastTickerIdx = idx0; updateTicker(f0[0]); }}
        requestAnimationFrame(render);
      }}
      requestAnimationFrame(render);
    </script>
    </body>
    </html>
    """
    st.iframe(html_code, height=760)


# --- Боковая панель ---
st.sidebar.header("🌍 Лига и режим")
league_choice = st.sidebar.selectbox(
    "Выбери лигу:",
    ["НХЛ + КХЛ", "КХЛ", "НХЛ"],
    index=0,
    key="league_selector",
)
all_teams = get_league_team_names(league_choice)

mode = st.sidebar.radio(
    "Режим игры:",
    ["🛠️ Собрать команду (Драфт)", "⚡ Быстрый матч (готовые клубы)"],
)
st.sidebar.divider()

if mode == "🛠️ Собрать команду (Драфт)":
    # Если пользователь переключил лигу, автоматически пересобираем пул драфта под эту лигу
    if st.session_state.get("active_league") != league_choice:
        st.session_state["active_league"] = league_choice
        st.session_state["draft_board"] = generate_draft_board(league_choice)
        st.session_state["draft_version"] = st.session_state.get("draft_version", 0) + 1
        for k in list(st.session_state.keys()):
            if k.startswith(("df_", "dd_", "dg_")):
                del st.session_state[k]

    st.sidebar.subheader("1. Твоя франшиза (цветная)")
    franchise_name = st.sidebar.selectbox("Франшиза", all_teams, index=0, key="draft_franchise")
    st.sidebar.markdown(
        f'<div style="display:flex; align-items:center; gap:10px; margin: 4px 0 10px 0;">'
        f'<img src="{get_team_logo(franchise_name, league_choice)}" width="44" height="44" '
        f'style="background:#ffffff; border-radius:8px; padding:3px; object-fit:contain;" />'
        f'<strong>{franchise_name}</strong></div>',
        unsafe_allow_html=True,
    )
    form_a = st.sidebar.slider("Форма твоей команды", -5, 5, 0, key="draft_form_a")

    st.sidebar.divider()
    st.sidebar.subheader("2. Соперник (белая форма)")
    opp_options = [t for t in all_teams if t != franchise_name]
    opp_name = st.sidebar.selectbox("Соперник", opp_options, index=0, key="draft_opp")
    st.sidebar.markdown(
        f'<div style="display:flex; align-items:center; gap:10px; margin: 4px 0 10px 0;">'
        f'<img src="{get_team_logo(opp_name, league_choice)}" width="44" height="44" '
        f'style="background:#ffffff; border-radius:8px; padding:3px; object-fit:contain;" />'
        f'<strong>{opp_name}</strong></div>',
        unsafe_allow_html=True,
    )
    opp_goalies = get_team_goalie_labels(opp_name, league_choice)
    opp_starter = st.sidebar.selectbox("Вратарь соперника", opp_goalies, key="draft_opp_gk")
    form_b = st.sidebar.slider("Форма соперника", -5, 5, 0, key="draft_form_b")

    st.title(f"🛠️ Драфт состава: {franchise_name}")

    if "draft_board" not in st.session_state:
        st.session_state["draft_board"] = generate_draft_board(league_choice)
        st.session_state["draft_version"] = 0

    if st.session_state.pop("just_rerolled", False):
        st.toast("🎲 Пул игроков обновлён!")

    draft_expanded = ("replay" not in st.session_state) or st.session_state.get("keep_draft_open", False)
    v = st.session_state.get("draft_version", 0)

    with st.expander(f"📋 Собери 4 звена, 3 пары защиты и 2 вратарей ({league_choice} • Драфт #{v + 1})", expanded=draft_expanded):
        st.button(
            "🎲 Пересдать игроков (новый драфт)",
            key="reroll_draft",
            on_click=reroll_draft_callback,
        )

        board = st.session_state["draft_board"]
        picked_forwards: list[list[dict]] = []
        picked_defense: list[list[dict]] = []

        st.subheader("Нападение (по 5 вариантов на позицию)")
        pos_labels = ["Левый крайний (ЛН)", "Центр (Ц)", "Правый крайний (ПН)"]
        for l_idx, line_slots in enumerate(board["forwards"]):
            st.markdown(f"**{l_idx + 1}-е звено**")
            cols = st.columns(3)
            line_picks = []
            for s_idx, candidates in enumerate(line_slots):
                with cols[s_idx]:
                    choice = st.selectbox(
                        pos_labels[s_idx],
                        candidates,
                        format_func=format_skater_option,
                        key=f"df_{v}_{l_idx}_{s_idx}",
                    )
                    line_picks.append(choice)
            picked_forwards.append(line_picks)

        st.divider()
        st.subheader("Защита (по 5 вариантов на позицию)")
        d_labels = ["Левый защитник (ЛЗ)", "Правый защитник (ПЗ)"]
        for p_idx, pair_slots in enumerate(board["defense"]):
            st.markdown(f"**{p_idx + 1}-я пара**")
            cols = st.columns(2)
            pair_picks = []
            for s_idx, candidates in enumerate(pair_slots):
                with cols[s_idx]:
                    choice = st.selectbox(
                        d_labels[s_idx],
                        candidates,
                        format_func=format_skater_option,
                        key=f"dd_{v}_{p_idx}_{s_idx}",
                    )
                    pair_picks.append(choice)
            picked_defense.append(pair_picks)

        st.divider()
        st.subheader("Вратари (выбери 2 из 10 предложенных)")
        g_candidates = board["goalies"]
        picked_goalies = st.multiselect(
            "1-й выбранный станет основным вратарём, 2-й — запасным:",
            options=g_candidates,
            default=g_candidates[:2],
            max_selections=2,
            format_func=format_goalie_option,
            key=f"dg_{v}",
        )

    if len(picked_goalies) != 2:
        st.warning("Выбери ровно **2 вратарей** из 10 предложенных, чтобы начать матч!")
    else:
        if st.button(f"▶ Сыграть матч: {franchise_name} vs {opp_name}", type="primary", width="stretch", key="play_custom_btn"):
            with st.spinner("Формируем составы и симулируем матч..."):
                opp_gk_idx = opp_goalies.index(opp_starter)
                team_a, team_b, replacements = create_custom_vs_ai_teams(
                    franchise_name, opp_name,
                    picked_forwards, picked_defense, picked_goalies,
                    form_a, form_b, opp_gk_idx, league_choice,
                )
                st.session_state["replay"] = simulate_match_2d(team_a, team_b)
                st.session_state["replacements"] = replacements
                st.session_state["keep_draft_open"] = False
                st.session_state.pop("play_custom_btn", None)
                st.rerun()

else:
    st.sidebar.subheader("Хозяева (слева, цветная форма)")
    team_a_name = st.sidebar.selectbox("Команда 1", all_teams, index=0)
    st.sidebar.markdown(
        f'<div style="display:flex; align-items:center; gap:10px; margin: 4px 0 10px 0;">'
        f'<img src="{get_team_logo(team_a_name, league_choice)}" width="44" height="44" '
        f'style="background:#ffffff; border-radius:8px; padding:3px; object-fit:contain;" />'
        f'<strong>{team_a_name}</strong></div>',
        unsafe_allow_html=True,
    )
    goalies_a = get_team_goalie_labels(team_a_name, league_choice)
    starter_a = st.sidebar.selectbox("Стартовый вратарь", goalies_a, key="gk_a")
    form_a = st.sidebar.slider("Форма игроков", -5, 5, 0, key="form_a")

    st.sidebar.divider()
    st.sidebar.subheader("Гости (справа, белая форма)")
    away_options = [t for t in all_teams if t != team_a_name]
    team_b_name = st.sidebar.selectbox("Команда 2", away_options, index=0)
    st.sidebar.markdown(
        f'<div style="display:flex; align-items:center; gap:10px; margin: 4px 0 10px 0;">'
        f'<img src="{get_team_logo(team_b_name, league_choice)}" width="44" height="44" '
        f'style="background:#ffffff; border-radius:8px; padding:3px; object-fit:contain;" />'
        f'<strong>{team_b_name}</strong></div>',
        unsafe_allow_html=True,
    )
    goalies_b = get_team_goalie_labels(team_b_name, league_choice)
    starter_b = st.sidebar.selectbox("Стартовый вратарь", goalies_b, key="gk_b")
    form_b = st.sidebar.slider("Форма игроков", -5, 5, 0, key="form_b")

    st.title("🏒 2D Симулятор хоккейной лиги")

    with st.expander(f"📋 Сравнение выбранных команд и рейтинги ({league_choice}: {len(all_teams)} клубов)", expanded=("replay" not in st.session_state)):
        preview_a, _ = create_team_from_league(team_a_name, 0, 1, goalies_a.index(starter_a), form_a, league_choice)
        preview_b, _ = create_team_from_league(team_b_name, 1, 100, goalies_b.index(starter_b), form_b, league_choice)
        ra, rb = preview_a.get_ratings(), preview_b.get_ratings()

        c1, c2 = st.columns(2)
        with c1:
            render_team_header(preview_a)
            st.write(f"⚔️ Атака: **{ra['att']}** | 🛡️ Защита: **{ra['def']}** | 🧤 Вратари: **{ra['gk']}**")
        with c2:
            render_team_header(preview_b)
            st.write(f"⚔️ Атака: **{rb['att']}** | 🛡️ Защита: **{rb['def']}** | 🧤 Вратари: **{rb['gk']}**")

        st.caption(f"Клубы ({len(all_teams)}):")
        league_rows = []
        for t_name in all_teams:
            t_obj, _ = create_team_from_league(t_name, 0, 1, league=league_choice)
            r = t_obj.get_ratings()
            league_rows.append({
                "Лого": t_obj.logo,
                "Клуб": t_name,
                "Тег": t_obj.short_name,
                "⚔️ Атака": r["att"],
                "🛡️ Защита": r["def"],
                "🧤 Топ-вратарь": r["gk"],
                "1-е звено": ", ".join(p.name for p in t_obj.forward_lines[0]),
            })
        st.dataframe(
            league_rows, hide_index=True, width="stretch", height=340,
            column_config={"Лого": st.column_config.ImageColumn("Лого", width="small")},
        )

    if st.button(f"▶ Сыграть матч: {team_a_name} vs {team_b_name}", type="primary", width="stretch", key="play_quick_btn"):
        with st.spinner("Симулируем матч..."):
            idx_a = goalies_a.index(starter_a)
            idx_b = goalies_b.index(starter_b)
            team_a, team_b = create_match_teams(team_a_name, team_b_name, idx_a, idx_b, form_a, form_b, league_choice)
            st.session_state["replay"] = simulate_match_2d(team_a, team_b)
            st.session_state["replacements"] = []
            st.session_state.pop("play_quick_btn", None)
            st.rerun()

# --- Отображение результата матча ---
if "replay" in st.session_state:
    if st.session_state.get("replacements"):
        st.info(
            "🔄 **Автозамена совпадений у соперника** (игроки уже выбраны в твой состав): "
            + ", ".join(st.session_state["replacements"])
        )

    replay = st.session_state["replay"]
    team_a: Team = replay["team_a"]
    team_b: Team = replay["team_b"]

    render_rink_player(replay)

    st.divider()
    tab_stats, tab_goals, tab_log = st.tabs(["📊 Статистика игроков", "🚨 Авторы шайб", "📝 Полный протокол"])

    with tab_stats:
        c1, c2 = st.columns(2)
        with c1:
            render_team_box_score(team_a)
        with c2:
            render_team_box_score(team_b)

    with tab_goals:
        c1, c2 = st.columns(2)
        with c1:
            render_team_header(team_a)
            if team_a.scorers:
                for s in team_a.scorers:
                    st.write(f"• {s}")
            else:
                st.caption("Шайб не заброшено")
        with c2:
            render_team_header(team_b)
            if team_b.scorers:
                for s in team_b.scorers:
                    st.write(f"• {s}")
            else:
                st.caption("Шайб не заброшено")

    with tab_log:
        with st.container(height=360):
            for ev in replay["events"]:
                m = ev["minute"]
                prefix = f"`[{m:02d}']`" if isinstance(m, int) else f"`[{m}]`"
                st.markdown(f"{prefix} {ev['text']}")
elif mode == "⚡ Быстрый матч (готовые клубы)":
    st.info("Выбери две команды в меню слева и нажми **«▶ Сыграть матч»**!")