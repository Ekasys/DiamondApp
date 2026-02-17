/**
 * SportsApp Chart Utilities
 * Shared Plotly config & helper functions for all charts.
 */

const SportsCharts = {
    // Shared dark-theme layout defaults — Neon Stadium theme
    darkLayout: {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#b0b8c8', family: 'Inter, system-ui, sans-serif', size: 12 },
        margin: { t: 20, b: 50, l: 60, r: 20 },
        xaxis: { gridcolor: 'rgba(55, 65, 81, 0.4)', zerolinecolor: 'rgba(75, 85, 99, 0.5)', gridwidth: 1 },
        yaxis: { gridcolor: 'rgba(55, 65, 81, 0.4)', zerolinecolor: 'rgba(75, 85, 99, 0.5)', gridwidth: 1 },
    },

    plotConfig: {
        responsive: true,
        displayModeBar: false,
    },

    colors: {
        blue: '#60a5fa',
        red: '#f87171',
        green: '#34d399',
        yellow: '#fbbf24',
        purple: '#a78bfa',
        pink: '#f472b6',
        cyan: '#22d3ee',
        orange: '#fb923c',
        sequence: ['#60a5fa', '#f87171', '#34d399', '#fbbf24', '#a78bfa', '#f472b6', '#22d3ee', '#fb923c'],
    },

    /**
     * Merge user layout with dark theme defaults.
     */
    layout(overrides) {
        return Object.assign({}, this.darkLayout, overrides, {
            xaxis: Object.assign({}, this.darkLayout.xaxis, overrides?.xaxis || {}),
            yaxis: Object.assign({}, this.darkLayout.yaxis, overrides?.yaxis || {}),
        });
    },

    /**
     * Create a WPA line chart for a game.
     */
    wpaChart(elementId, plays, awayName, homeName) {
        const x = plays.map((_, i) => i + 1);
        const y = plays.map(p => p.win_prob_after * 100);
        const hover = plays.map(p =>
            `Inn ${p.inning} ${p.half}: ${p.event}<br>WP: ${(p.win_prob_after * 100).toFixed(1)}%`
        );

        Plotly.newPlot(elementId, [{
            x, y,
            type: 'scatter',
            mode: 'lines',
            fill: 'tozeroy',
            line: { color: this.colors.blue, width: 2.5, shape: 'spline' },
            fillcolor: 'rgba(96, 165, 250, 0.06)',
            text: hover,
            hoverinfo: 'text',
        }], this.layout({
            xaxis: { title: 'Play #', color: '#9ca3af' },
            yaxis: { title: 'Home Win Probability (%)', color: '#9ca3af', range: [0, 100] },
            shapes: [{
                type: 'line',
                x0: 0, x1: x.length,
                y0: 50, y1: 50,
                line: { color: '#6b7280', width: 1, dash: 'dash' },
            }],
            annotations: [
                { x: 0.02, y: 0.98, xref: 'paper', yref: 'paper', text: homeName || 'Home', showarrow: false, font: { color: '#3b82f6', size: 12 } },
                { x: 0.02, y: 0.02, xref: 'paper', yref: 'paper', text: awayName || 'Away', showarrow: false, font: { color: '#ef4444', size: 12 } },
            ],
        }), this.plotConfig);
    },

    /**
     * Create a pitch usage donut chart.
     */
    usageDonut(elementId, pitches) {
        const labels = pitches.map(p => p.pitch_type_name);
        const values = pitches.map(p => p.usage_pct);

        Plotly.newPlot(elementId, [{
            labels, values,
            type: 'pie',
            hole: 0.45,
            textinfo: 'label+percent',
            textfont: { color: '#e5e7eb', size: 11 },
            marker: { colors: this.colors.sequence },
            hovertemplate: '%{label}: %{value:.1f}%<extra></extra>',
        }], this.layout({
            showlegend: false,
            margin: { t: 10, b: 10, l: 10, r: 10 },
        }), this.plotConfig);
    },

    /**
     * Create a horizontal bar chart (for SHAP waterfall, leaderboards).
     */
    horizontalBar(elementId, names, values, opts = {}) {
        const colors = values.map(v => v > 0 ? this.colors.blue : this.colors.red);

        Plotly.newPlot(elementId, [{
            type: 'bar',
            x: values,
            y: names,
            orientation: 'h',
            marker: { color: colors, opacity: 0.85 },
            hovertemplate: '%{y}: %{x:.4f}<extra></extra>',
        }], this.layout({
            margin: { l: opts.leftMargin || 200, r: 40, t: 20, b: 50 },
            xaxis: { title: opts.xTitle || 'Value' },
            yaxis: { autorange: 'reversed' },
        }), this.plotConfig);
    },

    /**
     * Run differential gauge - mini visual for team pages.
     */
    runDiffGauge(elementId, value, label) {
        const color = value > 0 ? this.colors.green : value < 0 ? this.colors.red : this.colors.yellow;
        Plotly.newPlot(elementId, [{
            type: 'indicator',
            mode: 'number+delta',
            value: value,
            number: { font: { color: color, size: 36 }, prefix: value > 0 ? '+' : '' },
            title: { text: label || 'Run Diff', font: { size: 14, color: '#9ca3af' } },
        }], this.layout({
            margin: { t: 40, b: 10, l: 10, r: 10 },
            height: 120,
        }), this.plotConfig);
    },

    // ── Favorites / Watchlist (localStorage) ──

    favorites: {
        _key: 'sportsapp_favorites',

        _load() {
            try {
                return JSON.parse(localStorage.getItem(this._key)) || { players: [], teams: [] };
            } catch { return { players: [], teams: [] }; }
        },

        _save(data) {
            localStorage.setItem(this._key, JSON.stringify(data));
        },

        toggle(type, id, name) {
            const data = this._load();
            const list = data[type] || [];
            const idx = list.findIndex(f => f.id === id);
            if (idx >= 0) {
                list.splice(idx, 1);
            } else {
                list.push({ id, name, added: Date.now() });
            }
            data[type] = list;
            this._save(data);
            return idx < 0; // true = added, false = removed
        },

        isFavorite(type, id) {
            const data = this._load();
            return (data[type] || []).some(f => f.id === id);
        },

        getAll(type) {
            return this._load()[type] || [];
        },
    },

    /**
     * Initialize favorite buttons on the page.
     */
    initFavorites() {
        document.querySelectorAll('.fav-btn').forEach(btn => {
            const type = btn.dataset.favType;
            const id = parseInt(btn.dataset.favId, 10);
            if (this.favorites.isFavorite(type, id)) {
                btn.classList.add('active');
                btn.querySelector('svg')?.setAttribute('fill', 'currentColor');
            }
            btn.addEventListener('click', (e) => {
                e.preventDefault();
                e.stopPropagation();
                const name = btn.dataset.favName || '';
                const added = this.favorites.toggle(type, id, name);
                btn.classList.toggle('active', added);
                const svg = btn.querySelector('svg');
                if (svg) svg.setAttribute('fill', added ? 'currentColor' : 'none');
            });
        });
    },

    /**
     * Render the favorites sidebar/dropdown.
     */
    renderFavoritesWidget(containerId) {
        const el = document.getElementById(containerId);
        if (!el) return;
        const players = this.favorites.getAll('players');
        const teams = this.favorites.getAll('teams');
        if (!players.length && !teams.length) {
            el.innerHTML = '<p class="text-gray-500 text-xs text-center py-3">No favorites yet. Click the star on any player or team page.</p>';
            return;
        }
        let html = '';
        if (teams.length) {
            html += '<p class="text-xs text-gray-400 uppercase tracking-wider mb-2">Teams</p>';
            html += '<div class="space-y-1 mb-3">';
            teams.forEach(t => {
                html += `<a href="/teams/${t.id}" class="block text-sm text-blue-400 hover:text-blue-300 truncate">${t.name}</a>`;
            });
            html += '</div>';
        }
        if (players.length) {
            html += '<p class="text-xs text-gray-400 uppercase tracking-wider mb-2">Players</p>';
            html += '<div class="space-y-1">';
            players.forEach(p => {
                html += `<a href="/players/${p.id}" class="block text-sm text-blue-400 hover:text-blue-300 truncate">${p.name}</a>`;
            });
            html += '</div>';
        }
        el.innerHTML = html;
    },

    /**
     * Client-side table sorting.
     */
    enableTableSort(tableId) {
        const table = document.getElementById(tableId);
        if (!table) return;

        const headers = table.querySelectorAll('th.sortable');
        headers.forEach((th, colIdx) => {
            th.addEventListener('click', () => {
                const tbody = table.querySelector('tbody');
                const rows = Array.from(tbody.querySelectorAll('tr'));
                const isAsc = th.classList.contains('sort-asc');

                // Clear all sort indicators
                headers.forEach(h => h.classList.remove('sort-asc', 'sort-desc'));

                // Sort
                rows.sort((a, b) => {
                    const aVal = a.cells[colIdx]?.textContent.trim();
                    const bVal = b.cells[colIdx]?.textContent.trim();
                    const aNum = parseFloat(aVal.replace(/[+%]/g, ''));
                    const bNum = parseFloat(bVal.replace(/[+%]/g, ''));

                    if (!isNaN(aNum) && !isNaN(bNum)) {
                        return isAsc ? bNum - aNum : aNum - bNum;
                    }
                    return isAsc
                        ? bVal.localeCompare(aVal)
                        : aVal.localeCompare(bVal);
                });

                th.classList.add(isAsc ? 'sort-desc' : 'sort-asc');
                rows.forEach(row => tbody.appendChild(row));
            });
        });
    },
};
