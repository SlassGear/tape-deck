"""Interactive HTML5 Audio Review Studio generator and local HTTP server."""

from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
from datetime import datetime
from pathlib import Path
from typing import Any

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__</title>
<style>
  :root {
    --bg: #0b0e14;
    --bg-elev: #121722;
    --bg-card: #161c29;
    --bg-card-hover: #1c2436;
    --border: rgba(255, 255, 255, 0.08);
    --border-strong: rgba(255, 255, 255, 0.16);
    --text: #eef2f8;
    --text-muted: #93a1b8;
    --text-dim: #66758f;
    --accent: #38bdf8;
    --accent-2: #a855f7;
    --success: #22c55e;
    --warn: #f59e0b;
    --radius: 14px;
    --shadow: 0 10px 30px rgba(0, 0, 0, 0.35);
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    background: radial-gradient(circle at 15% 0%, #172033 0%, var(--bg) 48%);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Noto Sans SC", Roboto, sans-serif;
    line-height: 1.55;
    min-height: 100vh;
  }
  body { padding-bottom: 110px; }

  .container {
    max-width: 1360px;
    margin: 0 auto;
    padding: 28px 24px 48px;
  }

  /* Header */
  .hero {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 20px;
    padding: 24px 28px;
    border-radius: 18px;
    background: linear-gradient(135deg, rgba(56, 189, 248, 0.11), rgba(168, 85, 247, 0.10) 60%, rgba(22, 28, 41, 0.92));
    border: 1px solid var(--border-strong);
    box-shadow: var(--shadow);
    margin-bottom: 22px;
  }
  .hero h1 {
    margin: 0 0 6px;
    font-size: 26px;
    font-weight: 700;
    letter-spacing: -0.02em;
  }
  .hero-sub {
    color: var(--text-muted);
    font-size: 14px;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }
  .pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 12px;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid var(--border);
    color: var(--text);
  }
  .pill code {
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11.5px;
    color: #7dd3fc;
  }
  .hero-stats {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
  }
  .stat-box {
    background: rgba(11, 14, 20, 0.65);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px 14px;
    min-width: 112px;
  }
  .stat-label { font-size: 11px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 0.04em; }
  .stat-val { font-size: 19px; font-weight: 700; margin-top: 2px; }

  /* Toolbar */
  .toolbar {
    position: sticky;
    top: 10px;
    z-index: 40;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    border-radius: 14px;
    background: rgba(18, 23, 34, 0.88);
    backdrop-filter: blur(14px);
    border: 1px solid var(--border-strong);
    margin-bottom: 24px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3);
  }
  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .filter-btn {
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.03);
    color: var(--text-muted);
    padding: 6px 12px;
    border-radius: 999px;
    font-size: 12.5px;
    cursor: pointer;
    transition: all 0.16s ease;
  }
  .filter-btn:hover { background: rgba(255, 255, 255, 0.09); color: var(--text); }
  .filter-btn.active {
    background: var(--accent);
    color: #061018;
    border-color: transparent;
    font-weight: 600;
  }
  .toolbar-actions {
    display: flex;
    gap: 8px;
    align-items: center;
  }
  .btn {
    border: 1px solid var(--border-strong);
    background: rgba(255, 255, 255, 0.06);
    color: var(--text);
    padding: 7px 13px;
    border-radius: 10px;
    font-size: 12.5px;
    font-weight: 500;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: background 0.15s ease, transform 0.1s ease;
    text-decoration: none;
  }
  .btn:hover { background: rgba(255, 255, 255, 0.13); }
  .btn:active { transform: scale(0.98); }
  .btn-primary {
    background: linear-gradient(135deg, #0ea5e9, #6366f1);
    border-color: transparent;
    color: #fff;
  }
  .btn-primary:hover { filter: brightness(1.08); }

  /* Genre Section */
  .genre-section {
    background: var(--bg-elev);
    border: 1px solid var(--border);
    border-radius: 18px;
    padding: 20px 22px 22px;
    margin-bottom: 24px;
    position: relative;
    overflow: hidden;
  }
  .genre-section::before {
    content: "";
    position: absolute;
    left: 0; top: 0; bottom: 0;
    width: 4px;
    background: var(--genre-accent, var(--accent));
  }
  .genre-header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 16px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--border);
  }
  .genre-title-wrap {
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 10px;
  }
  .genre-num {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.08);
    color: var(--genre-accent, var(--accent));
  }
  .genre-title {
    margin: 0;
    font-size: 20px;
    font-weight: 700;
  }
  .genre-en {
    color: var(--text-dim);
    font-size: 13.5px;
  }
  .genre-pref {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--text-muted);
  }
  .pref-btn {
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.03);
    color: var(--text-muted);
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    cursor: pointer;
    transition: all 0.15s ease;
  }
  .pref-btn:hover { color: var(--text); background: rgba(255, 255, 255, 0.08); }
  .pref-btn.selected {
    background: rgba(56, 189, 248, 0.2);
    border-color: #38bdf8;
    color: #e0f2fe;
    font-weight: 600;
  }

  /* Two-column A/B Grid */
  .pair-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
  }
  @media (max-width: 960px) {
    .pair-grid { grid-template-columns: 1fr; }
  }

  .track-card {
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    transition: border-color 0.2s ease, box-shadow 0.2s ease;
  }
  .track-card.playing {
    border-color: var(--genre-accent, var(--accent));
    box-shadow: 0 0 0 1px var(--genre-accent, var(--accent)), 0 10px 28px rgba(0, 0, 0, 0.35);
  }
  .track-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }
  .variant-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
  }
  .variant-generic {
    background: rgba(56, 189, 248, 0.14);
    color: #7dd3fc;
    border: 1px solid rgba(56, 189, 248, 0.35);
  }
  .variant-ambient {
    background: rgba(168, 85, 247, 0.16);
    color: #d8b4fe;
    border: 1px solid rgba(168, 85, 247, 0.4);
  }
  .track-actions-mini {
    display: flex;
    gap: 6px;
    align-items: center;
  }
  .mini-btn {
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.04);
    color: var(--text-muted);
    padding: 4px 8px;
    border-radius: 8px;
    font-size: 11.5px;
    cursor: pointer;
    text-decoration: none;
  }
  .mini-btn:hover { background: rgba(255, 255, 255, 0.12); color: var(--text); }
  .mini-btn.active { border-color: var(--accent); color: #7dd3fc; background: rgba(56, 189, 248, 0.15); }

  /* Custom Player */
  .player-box {
    background: rgba(9, 12, 18, 0.72);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .player-row {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .play-btn {
    width: 42px;
    height: 42px;
    border-radius: 50%;
    border: none;
    background: var(--genre-accent, var(--accent));
    color: #061018;
    font-size: 16px;
    font-weight: 700;
    cursor: pointer;
    flex-shrink: 0;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    transition: transform 0.12s ease, filter 0.15s ease;
  }
  .play-btn:hover { filter: brightness(1.1); transform: scale(1.04); }
  .seek-wrap {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 5px;
  }
  .viz-bars {
    display: flex;
    align-items: flex-end;
    gap: 2px;
    height: 24px;
    overflow: hidden;
  }
  .viz-bar {
    flex: 1;
    border-radius: 2px;
    background: rgba(255, 255, 255, 0.14);
    height: 25%;
    transition: height 0.12s ease, background 0.2s ease;
  }
  .track-card.playing .viz-bar {
    background: var(--genre-accent, var(--accent));
    opacity: 0.85;
  }
  input[type="range"].seek {
    width: 100%;
    accent-color: var(--genre-accent, var(--accent));
    cursor: pointer;
    height: 5px;
    margin: 0;
  }
  .time-row {
    display: flex;
    justify-content: space-between;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 11.5px;
    color: var(--text-dim);
  }

  /* Prompt & Meta */
  .prompt-box {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 13px;
    color: #d6e0f0;
  }
  .prompt-label {
    font-size: 11px;
    color: var(--text-dim);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 4px;
    display: flex;
    justify-content: space-between;
  }
  .meta-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .chip {
    font-size: 11.5px;
    padding: 2px 8px;
    border-radius: 6px;
    background: rgba(255, 255, 255, 0.05);
    color: var(--text-muted);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }
  details.plan-details {
    font-size: 12px;
    color: var(--text-muted);
    background: rgba(0, 0, 0, 0.22);
    border-radius: 8px;
    padding: 6px 10px;
    border: 1px solid var(--border);
  }
  details.plan-details summary {
    cursor: pointer;
    color: var(--text-dim);
    user-select: none;
  }
  details.plan-details p {
    margin: 6px 0 0;
    color: #c2cfe4;
  }

  /* Review controls */
  .review-box {
    border-top: 1px dashed var(--border);
    padding-top: 10px;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }
  .stars-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
  }
  .stars {
    display: inline-flex;
    gap: 4px;
  }
  .star-btn {
    border: none;
    background: none;
    font-size: 19px;
    cursor: pointer;
    color: #3a455a;
    padding: 0 1px;
    transition: transform 0.1s ease, color 0.15s ease;
  }
  .star-btn:hover { transform: scale(1.18); }
  .star-btn.filled { color: #fbbf24; }
  .tag-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
  }
  .tag-chip {
    border: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.03);
    color: var(--text-dim);
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 999px;
    cursor: pointer;
  }
  .tag-chip.selected {
    background: rgba(34, 197, 94, 0.16);
    border-color: rgba(34, 197, 94, 0.5);
    color: #86efac;
  }
  .note-input {
    width: 100%;
    background: rgba(9, 12, 18, 0.7);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 7px 10px;
    color: var(--text);
    font-size: 12.5px;
    font-family: inherit;
    resize: vertical;
    min-height: 36px;
  }
  .note-input:focus { outline: none; border-color: var(--accent); }

  /* Sticky Bottom Now Playing Bar */
  .dock {
    position: fixed;
    left: 0; right: 0; bottom: 0;
    z-index: 60;
    background: rgba(13, 17, 26, 0.94);
    backdrop-filter: blur(18px);
    border-top: 1px solid var(--border-strong);
    padding: 12px 24px;
    display: flex;
    align-items: center;
    gap: 18px;
    box-shadow: 0 -10px 30px rgba(0, 0, 0, 0.5);
  }
  .dock-info {
    min-width: 220px;
    max-width: 280px;
  }
  .dock-title {
    font-size: 13.5px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .dock-sub {
    font-size: 11.5px;
    color: var(--text-muted);
  }
  .dock-controls {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .dock-seek {
    flex: 1;
    display: flex;
    align-items: center;
    gap: 10px;
  }
  .dock-seek input { flex: 1; accent-color: var(--accent); }
  .dock-time {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    color: var(--text-muted);
    min-width: 82px;
    text-align: center;
  }
  .dock-vol {
    display: flex;
    align-items: center;
    gap: 6px;
    width: 120px;
  }
  .dock-vol input { width: 85px; accent-color: var(--accent); }
  .toast {
    position: fixed;
    top: 20px;
    right: 24px;
    background: #1e293b;
    border: 1px solid var(--accent);
    color: var(--text);
    padding: 10px 16px;
    border-radius: 10px;
    font-size: 13px;
    z-index: 99;
    opacity: 0;
    pointer-events: none;
    transform: translateY(-8px);
    transition: all 0.22s ease;
  }
  .toast.show { opacity: 1; transform: translateY(0); }
</style>
</head>
<body>
<div class="container">
  <header class="hero">
    <div>
      <h1 id="pageTitle">ACE Music V1 Flash · 8 大音乐类型双提示词对比评测</h1>
      <div class="hero-sub">
        <span class="pill">模型 <code>ACE-Music/ACE-Music-V1-Flash</code></span>
        <span class="pill" id="genDatePill">本地推理生成</span>
        <span class="pill">48 kHz Stereo · 通用提示词 vs 定制氛围提示词</span>
      </div>
    </div>
    <div class="hero-stats">
      <div class="stat-box">
        <div class="stat-label">音乐类型</div>
        <div class="stat-val" id="statGenres">8</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">测试曲目</div>
        <div class="stat-val" id="statTracks">16</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">平均生成耗时</div>
        <div class="stat-val" id="statAvgTime">--</div>
      </div>
      <div class="stat-box">
        <div class="stat-label">已评审</div>
        <div class="stat-val" id="statReviewed">0 / 16</div>
      </div>
    </div>
  </header>

  <div class="toolbar">
    <div class="filter-bar" id="filterBar"></div>
    <div class="toolbar-actions">
      <button class="btn" id="btnCopyMd" title="复制 Markdown 评审报告">复制 Markdown 报告</button>
      <button class="btn btn-primary" id="btnExportJson" title="导出 JSON 评审记录">导出评审 JSON</button>
    </div>
  </div>

  <main id="genresRoot"></main>
</div>

<div class="dock">
  <div class="dock-info">
    <div class="dock-title" id="dockTitle">点击任意曲目开始试听</div>
    <div class="dock-sub" id="dockSub">支持 A/B 同时间点瞬切对比</div>
  </div>
  <div class="dock-controls">
    <button class="btn" id="dockPrev" title="上一首">⏮</button>
    <button class="btn btn-primary" id="dockPlay" title="播放/暂停">▶</button>
    <button class="btn" id="dockNext" title="下一首">⏭</button>
    <button class="btn" id="dockSwapAB" title="在同类型 A/B 版本间同时间点切换">⇄ A/B 瞬切</button>
  </div>
  <div class="dock-seek">
    <span class="dock-time" id="dockCur">0:00</span>
    <input type="range" id="dockRange" min="0" max="100" step="0.1" value="0" />
    <span class="dock-time" id="dockDur">0:00</span>
  </div>
  <div class="dock-vol">
    <span>🔊</span>
    <input type="range" id="dockVol" min="0" max="1" step="0.02" value="0.9" />
  </div>
</div>

<div class="toast" id="toast"></div>
<audio id="globalAudio" preload="metadata"></audio>

<script>
const REVIEW_DATA = __REVIEW_DATA_JSON__;
const STORAGE_KEY = "ace_music_flash_review_v1";
const QUICK_TAGS = ["音质惊艳", "氛围感强", "旋律抓耳", "配器还原", "层次丰富", "节奏略乱", "可继续微调"];

let state = loadState();
let activeFilter = "all";
let currentTrackId = null;
let loopCurrent = false;
const audio = document.getElementById("globalAudio");
const vizTimers = {};

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw);
  } catch (e) {}
  return { tracks: {}, genrePref: {} };
}

function saveState() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch (e) {}
  updateStats();
}

function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), 2200);
}

function fmtTime(sec) {
  if (!isFinite(sec) || sec < 0) return "0:00";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s < 10 ? "0" : ""}${s}`;
}

function allTracks() {
  return REVIEW_DATA.tracks || [];
}

function getTrackById(id) {
  return allTracks().find(t => t.id === id) || null;
}

function getPartnerTrack(track) {
  if (!track) return null;
  const targetVar = track.variant === "generic" ? "ambient" : "generic";
  return allTracks().find(t => t.genre_key === track.genre_key && t.variant === targetVar) || null;
}

function groupByGenre(tracks) {
  const map = new Map();
  for (const t of tracks) {
    if (!map.has(t.genre_key)) {
      map.set(t.genre_key, {
        genre_index: t.genre_index,
        genre_key: t.genre_key,
        genre_zh: t.genre_zh,
        genre_en: t.genre_en,
        accent: t.accent || "#38bdf8",
        tracks: []
      });
    }
    map.get(t.genre_key).tracks.push(t);
  }
  return Array.from(map.values()).sort((a, b) => a.genre_index - b.genre_index);
}

function updateStats() {
  const tracks = allTracks();
  const genres = groupByGenre(tracks);
  document.getElementById("statGenres").textContent = genres.length;
  document.getElementById("statTracks").textContent = tracks.length;
  const elapsedVals = tracks.map(t => t.elapsed_seconds).filter(v => typeof v === "number" && v > 0);
  if (elapsedVals.length) {
    const avg = elapsedVals.reduce((a, b) => a + b, 0) / elapsedVals.length;
    document.getElementById("statAvgTime").textContent = `${avg.toFixed(1)}s`;
  }
  let reviewed = 0;
  for (const t of tracks) {
    const r = state.tracks[t.id];
    if (r && (r.rating > 0 || (r.note && r.note.trim()) || (r.tags && r.tags.length))) {
      reviewed++;
    }
  }
  document.getElementById("statReviewed").textContent = `${reviewed} / ${tracks.length}`;
}

function renderFilterBar() {
  const bar = document.getElementById("filterBar");
  const genres = groupByGenre(allTracks());
  const items = [
    { key: "all", label: `全部类型 (${genres.length})` },
    ...genres.map(g => ({ key: g.genre_key, label: `${String(g.genre_index).padStart(2, "0")} ${g.genre_zh}` }))
  ];
  bar.innerHTML = items.map(it =>
    `<button class="filter-btn ${activeFilter === it.key ? "active" : ""}" data-filter="${it.key}">${it.label}</button>`
  ).join("");
  bar.querySelectorAll(".filter-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      activeFilter = btn.dataset.filter;
      renderFilterBar();
      renderGenres();
    });
  });
}

function seedBarHeights(trackId) {
  let h = 2166136261;
  for (let i = 0; i < trackId.length; i++) {
    h ^= trackId.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  const bars = [];
  for (let i = 0; i < 36; i++) {
    h = Math.imul(h ^ (i * 37), 16777619);
    const pct = 18 + (Math.abs(h) % 72);
    bars.push(pct);
  }
  return bars;
}

function renderTrackCard(track) {
  const review = state.tracks[track.id] || { rating: 0, tags: [], note: "" };
  const isPlaying = currentTrackId === track.id && !audio.paused;
  const variantClass = track.variant === "generic" ? "variant-generic" : "variant-ambient";
  const variantPrefix = track.variant === "generic" ? "A · 通用提示词" : "B · 定制氛围提示词";
  const plan = track.plan || {};
  const bars = seedBarHeights(track.id);
  const actualDur = track.duration_seconds || plan.duration || track.duration || 45;
  const rtf = (track.elapsed_seconds && actualDur) ? (actualDur / track.elapsed_seconds).toFixed(2) + "x" : "--";

  return `
    <article class="track-card ${currentTrackId === track.id ? "playing" : ""}" id="card-${track.id}" data-track-id="${track.id}">
      <div class="track-top">
        <span class="variant-badge ${variantClass}">${variantPrefix}</span>
        <div class="track-actions-mini">
          <button class="mini-btn" data-action="swap" data-id="${track.id}" title="切到另一版本同时间点">⇄ 对比另一版</button>
          <button class="mini-btn" data-action="copy-prompt" data-id="${track.id}" title="复制提示词">复制 Prompt</button>
          <a class="mini-btn" href="${track.audio_url}" download="${track.filename}" title="下载音频">⬇ 下载</a>
        </div>
      </div>

      <div class="player-box">
        <div class="player-row">
          <button class="play-btn" data-action="play" data-id="${track.id}">${isPlaying ? "⏸" : "▶"}</button>
          <div class="seek-wrap">
            <div class="viz-bars" id="viz-${track.id}">
              ${bars.map(p => `<div class="viz-bar" style="height:${p}%"></div>`).join("")}
            </div>
            <input type="range" class="seek" id="seek-${track.id}" min="0" max="${actualDur}" step="0.1" value="0" data-action="seek" data-id="${track.id}" />
            <div class="time-row">
              <span id="cur-${track.id}">0:00</span>
              <span id="dur-${track.id}">${fmtTime(actualDur)}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="prompt-box">
        <div class="prompt-label">
          <span>Prompt 提示词</span>
          <span>Seed ${track.seed ?? "?"}</span>
        </div>
        <div>${escapeHtml(track.prompt)}</div>
      </div>

      <div class="meta-chips">
        <span class="chip">BPM: ${plan.bpm ?? track.bpm ?? "?"}</span>
        <span class="chip">Key: ${plan.keyscale ?? track.keyscale ?? "?"}</span>
        <span class="chip">时长: ${Number(actualDur).toFixed(1)}s</span>
        <span class="chip">耗时: ${track.elapsed_seconds ? track.elapsed_seconds.toFixed(1) + "s" : "--"}</span>
        <span class="chip">实时倍率: ${rtf}</span>
      </div>

      ${plan.caption ? `
      <details class="plan-details">
        <summary>查看模型内部 Plan 解析（ACE Music 自动展开的编曲计划）</summary>
        <p>${escapeHtml(plan.caption)}</p>
      </details>` : ""}

      <div class="review-box">
        <div class="stars-row">
          <div class="stars" data-id="${track.id}">
            ${[1, 2, 3, 4, 5].map(n => `
              <button class="star-btn ${review.rating >= n ? "filled" : ""}" data-action="rate" data-id="${track.id}" data-val="${n}" title="${n} 星">★</button>
            `).join("")}
          </div>
          <span style="font-size:11.5px;color:var(--text-dim)">${review.rating ? review.rating + " / 5 分" : "点击评分"}</span>
        </div>
        <div class="tag-chips">
          ${QUICK_TAGS.map(tag => `
            <button class="tag-chip ${(review.tags || []).includes(tag) ? "selected" : ""}" data-action="tag" data-id="${track.id}" data-tag="${tag}">${tag}</button>
          `).join("")}
        </div>
        <textarea class="note-input" placeholder="写下你的听感、编曲评价或提示词改进建议..." data-action="note" data-id="${track.id}">${escapeHtml(review.note || "")}</textarea>
      </div>
    </article>
  `;
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderGenres() {
  const root = document.getElementById("genresRoot");
  let genres = groupByGenre(allTracks());
  if (activeFilter !== "all") {
    genres = genres.filter(g => g.genre_key === activeFilter);
  }

  root.innerHTML = genres.map(g => {
    const pref = state.genrePref[g.genre_key] || "";
    const genericTrack = g.tracks.find(t => t.variant === "generic");
    const ambientTrack = g.tracks.find(t => t.variant === "ambient");
    return `
      <section class="genre-section" style="--genre-accent:${g.accent}">
        <div class="genre-header">
          <div class="genre-title-wrap">
            <span class="genre-num">#${String(g.genre_index).padStart(2, "0")}</span>
            <h2 class="genre-title">${escapeHtml(g.genre_zh)}</h2>
            <span class="genre-en">${escapeHtml(g.genre_en)}</span>
          </div>
          <div class="genre-pref">
            <span>本组偏好：</span>
            ${[
              ["generic", "A 通用更佳"],
              ["ambient", "B 定制氛围更佳"],
              ["both", "两者都很棒"],
              ["needs_work", "都需调优"]
            ].map(([k, label]) => `
              <button class="pref-btn ${pref === k ? "selected" : ""}" data-action="pref" data-genre="${g.genre_key}" data-val="${k}">${label}</button>
            `).join("")}
          </div>
        </div>
        <div class="pair-grid">
          ${genericTrack ? renderTrackCard(genericTrack) : ""}
          ${ambientTrack ? renderTrackCard(ambientTrack) : ""}
        </div>
      </section>
    `;
  }).join("");

  bindEvents();
  syncPlayUI();
}

function bindEvents() {
  document.querySelectorAll('[data-action="play"]').forEach(btn => {
    btn.addEventListener("click", () => togglePlayTrack(btn.dataset.id));
  });
  document.querySelectorAll('[data-action="swap"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const tr = getTrackById(btn.dataset.id);
      const partner = getPartnerTrack(tr);
      if (partner) {
        const t = currentTrackId === tr.id ? audio.currentTime : 0;
        playTrack(partner.id, t);
      }
    });
  });
  document.querySelectorAll('[data-action="copy-prompt"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const tr = getTrackById(btn.dataset.id);
      if (!tr) return;
      navigator.clipboard?.writeText(tr.prompt).then(() => showToast("已复制 Prompt 到剪贴板"));
    });
  });
  document.querySelectorAll('[data-action="seek"]').forEach(inp => {
    inp.addEventListener("input", () => {
      const id = inp.dataset.id;
      const val = parseFloat(inp.value);
      if (currentTrackId !== id) {
        playTrack(id, val);
      } else {
        audio.currentTime = val;
      }
    });
  });
  document.querySelectorAll('[data-action="rate"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.id;
      const val = parseInt(btn.dataset.val, 10);
      state.tracks[id] = state.tracks[id] || { rating: 0, tags: [], note: "" };
      state.tracks[id].rating = state.tracks[id].rating === val ? 0 : val;
      saveState();
      renderGenres();
    });
  });
  document.querySelectorAll('[data-action="tag"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.id;
      const tag = btn.dataset.tag;
      state.tracks[id] = state.tracks[id] || { rating: 0, tags: [], note: "" };
      const tags = new Set(state.tracks[id].tags || []);
      if (tags.has(tag)) tags.delete(tag); else tags.add(tag);
      state.tracks[id].tags = Array.from(tags);
      saveState();
      renderGenres();
    });
  });
  document.querySelectorAll('[data-action="note"]').forEach(el => {
    el.addEventListener("input", () => {
      const id = el.dataset.id;
      state.tracks[id] = state.tracks[id] || { rating: 0, tags: [], note: "" };
      state.tracks[id].note = el.value;
      saveState();
    });
  });
  document.querySelectorAll('[data-action="pref"]').forEach(btn => {
    btn.addEventListener("click", () => {
      const g = btn.dataset.genre;
      const val = btn.dataset.val;
      state.genrePref[g] = state.genrePref[g] === val ? "" : val;
      saveState();
      renderGenres();
    });
  });
}

function playTrack(id, seekTo = 0) {
  const tr = getTrackById(id);
  if (!tr) return;
  const switching = currentTrackId !== id;
  currentTrackId = id;
  if (switching || !audio.src.endsWith(tr.audio_url)) {
    audio.src = tr.audio_url;
    audio.load();
  }
  const startPlayback = () => {
    if (seekTo > 0 && isFinite(audio.duration)) {
      audio.currentTime = Math.min(seekTo, Math.max(0, audio.duration - 0.5));
    }
    audio.play().catch(() => {});
  };
  if (switching) {
    audio.addEventListener("loadedmetadata", startPlayback, { once: true });
  } else {
    startPlayback();
  }
  syncPlayUI();
}

function togglePlayTrack(id) {
  if (currentTrackId === id) {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
    syncPlayUI();
  } else {
    playTrack(id, 0);
  }
}

function syncPlayUI() {
  const tr = getTrackById(currentTrackId);
  const playing = !!tr && !audio.paused;

  document.querySelectorAll(".track-card").forEach(card => {
    const id = card.dataset.trackId;
    const isCur = id === currentTrackId;
    card.classList.toggle("playing", isCur && playing);
    const btn = card.querySelector('[data-action="play"]');
    if (btn) btn.textContent = (isCur && playing) ? "⏸" : "▶";
  });

  document.getElementById("dockPlay").textContent = playing ? "⏸" : "▶";
  if (tr) {
    document.getElementById("dockTitle").textContent = `${tr.genre_zh} · ${tr.variant_label_zh}`;
    document.getElementById("dockSub").textContent = `${tr.genre_en} · ${tr.filename}`;
  }
}

function animateVisualizer() {
  if (currentTrackId && !audio.paused) {
    const viz = document.getElementById(`viz-${currentTrackId}`);
    if (viz) {
      const bars = viz.children;
      const t = performance.now() / 180;
      for (let i = 0; i < bars.length; i++) {
        const wave = Math.sin(t + i * 0.55) * 0.5 + 0.5;
        const jitter = Math.sin(t * 2.1 + i * 1.3) * 0.25 + 0.25;
        const pct = Math.min(96, Math.max(12, Math.round((wave * 0.65 + jitter * 0.55) * 90)));
        bars[i].style.height = pct + "%";
      }
    }
  }
  requestAnimationFrame(animateVisualizer);
}

audio.addEventListener("play", syncPlayUI);
audio.addEventListener("pause", syncPlayUI);
audio.addEventListener("timeupdate", () => {
  if (!currentTrackId) return;
  const cur = audio.currentTime || 0;
  const dur = isFinite(audio.duration) ? audio.duration : 0;
  const seekEl = document.getElementById(`seek-${currentTrackId}`);
  const curEl = document.getElementById(`cur-${currentTrackId}`);
  const durEl = document.getElementById(`dur-${currentTrackId}`);
  if (seekEl && dur > 0) { seekEl.max = dur; seekEl.value = cur; }
  if (curEl) curEl.textContent = fmtTime(cur);
  if (durEl && dur > 0) durEl.textContent = fmtTime(dur);

  const dockRange = document.getElementById("dockRange");
  if (dur > 0) { dockRange.max = dur; dockRange.value = cur; }
  document.getElementById("dockCur").textContent = fmtTime(cur);
  document.getElementById("dockDur").textContent = fmtTime(dur);
});
audio.addEventListener("ended", () => {
  if (loopCurrent) {
    audio.currentTime = 0;
    audio.play().catch(() => {});
    return;
  }
  const tracks = allTracks();
  const idx = tracks.findIndex(t => t.id === currentTrackId);
  if (idx >= 0 && idx + 1 < tracks.length) {
    playTrack(tracks[idx + 1].id, 0);
  } else {
    syncPlayUI();
  }
});

document.getElementById("dockPlay").addEventListener("click", () => {
  if (!currentTrackId) {
    const first = allTracks()[0];
    if (first) playTrack(first.id, 0);
  } else {
    togglePlayTrack(currentTrackId);
  }
});
document.getElementById("dockPrev").addEventListener("click", () => {
  const tracks = allTracks();
  const idx = tracks.findIndex(t => t.id === currentTrackId);
  if (idx > 0) playTrack(tracks[idx - 1].id, 0);
});
document.getElementById("dockNext").addEventListener("click", () => {
  const tracks = allTracks();
  const idx = tracks.findIndex(t => t.id === currentTrackId);
  if (idx >= 0 && idx + 1 < tracks.length) playTrack(tracks[idx + 1].id, 0);
});
document.getElementById("dockSwapAB").addEventListener("click", () => {
  const tr = getTrackById(currentTrackId);
  const partner = getPartnerTrack(tr);
  if (partner) playTrack(partner.id, audio.currentTime || 0);
});
document.getElementById("dockRange").addEventListener("input", e => {
  if (currentTrackId) audio.currentTime = parseFloat(e.target.value);
});
document.getElementById("dockVol").addEventListener("input", e => {
  audio.volume = parseFloat(e.target.value);
});

function buildMarkdownReport() {
  const genres = groupByGenre(allTracks());
  const lines = [
    `# ${REVIEW_DATA.title}`,
    "",
    `- 模型: \`${REVIEW_DATA.model}\``,
    `- 生成时间: ${REVIEW_DATA.generated_at}`,
    ""
  ];
  for (const g of genres) {
    const pref = state.genrePref[g.genre_key] || "未选择";
    lines.push(`## ${String(g.genre_index).padStart(2, "0")}. ${g.genre_zh} (${g.genre_en}) — 偏好: ${pref}`);
    for (const t of g.tracks) {
      const r = state.tracks[t.id] || {};
      const stars = r.rating ? "★".repeat(r.rating) + "☆".repeat(5 - r.rating) : "未评分";
      const tags = (r.tags && r.tags.length) ? ` [${r.tags.join(", ")}]` : "";
      lines.push(`- **${t.variant_label_zh}** (\`${t.filename}\`): ${stars}${tags}`);
      if (r.note) lines.push(`  - 评语: ${r.note}`);
    }
    lines.push("");
  }
  return lines.join("\n");
}

document.getElementById("btnCopyMd").addEventListener("click", () => {
  const md = buildMarkdownReport();
  navigator.clipboard?.writeText(md).then(() => showToast("Markdown 评审报告已复制到剪贴板"));
});

document.getElementById("btnExportJson").addEventListener("click", () => {
  const payload = {
    exported_at: new Date().toISOString(),
    model: REVIEW_DATA.model,
    reviews: state,
    tracks: allTracks().map(t => ({
      id: t.id,
      genre: t.genre_zh,
      variant: t.variant,
      filename: t.filename,
      prompt: t.prompt,
      review: state.tracks[t.id] || null
    }))
  };
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "ace-music-review-export.json";
  a.click();
  showToast("已导出 ace-music-review-export.json");
});

// Init
document.getElementById("pageTitle").textContent = REVIEW_DATA.title;
document.getElementById("genDatePill").textContent = `生成于 ${REVIEW_DATA.generated_at}`;
renderFilterBar();
renderGenres();
updateStats();
requestAnimationFrame(animateVisualizer);
</script>
</body>
</html>
"""


def build_review_page(
    manifest_results_path: Path,
    review_html_path: Path,
    project_root: Path,
) -> Path:
    """Render the standalone interactive review HTML page from showcase results."""
    data = json.loads(manifest_results_path.read_text(encoding="utf-8"))
    review_html_path.parent.mkdir(parents=True, exist_ok=True)

    enriched_tracks: list[dict[str, Any]] = []
    for item in data.get("tracks", []):
        out_file = Path(item["output_path"])
        try:
            rel_from_review = os.path.relpath(out_file, review_html_path.parent)
        except ValueError:
            rel_from_review = str(out_file)
        audio_url = rel_from_review.replace(os.sep, "/")

        enriched = dict(item)
        enriched["audio_url"] = audio_url
        enriched_tracks.append(enriched)

    review_payload = {
        "title": data.get("title", "ACE Music V1 Flash · 音乐生成对比 Review"),
        "model": data.get("model", "ACE-Music/ACE-Music-V1-Flash"),
        "generated_at": data.get(
            "generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ),
        "tracks": enriched_tracks,
    }

    html = HTML_TEMPLATE.replace("__PAGE_TITLE__", review_payload["title"]).replace(
        "__REVIEW_DATA_JSON__",
        json.dumps(review_payload, ensure_ascii=False),
    )
    review_html_path.write_text(html, encoding="utf-8")
    return review_html_path


class _ReviewHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self.send_response(302)
            self.send_header("Location", "/review/index.html")
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, format: str, *args: Any) -> None:
        # Clean concise log
        print(f"[review-server] {self.address_string()} - {format % args}", flush=True)


def serve_review(project_root: Path, host: str = "127.0.0.1", port: int = 8788) -> None:
    """Serve the project directory so `/review/index.html` and audio files load cleanly."""
    handler = functools.partial(_ReviewHandler, directory=str(project_root))

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    with ReusableTCPServer((host, port), handler) as httpd:
        url = f"http://{host}:{port}/review/index.html"
        print(f"ACE Music Review Studio listening at: {url}", flush=True)
        print("Press Ctrl-C to stop.", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nReview server stopped.", flush=True)
