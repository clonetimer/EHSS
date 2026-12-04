(() => {
    const panel = document.getElementById("liveReplay");
    const picker = document.getElementById("liveReplayPicker");
    const status = document.getElementById("liveReplayStatus");
    const player = document.getElementById("liveReplayPlayer");
    const cursor = document.getElementById("liveReplayCursor");
    const time = document.getElementById("liveReplayTime");
    const frameLabel = document.getElementById("liveReplayFrame");
    const previous = document.getElementById("liveReplayPrevious");
    const next = document.getElementById("liveReplayNext");
    const play = document.getElementById("liveReplayPlay");
    const download = document.getElementById("liveReplayDownload");
    const config = document.getElementById("liveReplayConfiguration");
    const plotSwitch = [...panel.querySelectorAll(".live-replay-view-switch button")];
    const charts = [...panel.querySelectorAll(".live-replay-chart")].map(card => {
        const plot = card.querySelector(".live-replay-plot");
        const series = [...card.querySelectorAll("[data-channel]")].map(readout => {
            const marker = document.createElement("b");
            const color = readout.style.getPropertyValue("--series-color");
            marker.style.setProperty("--series-color", color);
            marker.setAttribute("aria-hidden", "true");
            plot.append(marker);
            return {readout, marker, color, key: readout.dataset.channel,
                dashed: readout.hasAttribute("data-dash"), output: readout.querySelector("output")};
        });
        return {card, series, canvas: plot.querySelector("canvas"), line: plot.querySelector("i"),
            scale: Number(card.dataset.scale), unit: card.dataset.unit, axes: null};
    });
    const history = document.querySelector('[data-tab="historyTab"]');
    const historyViews = [...document.querySelectorAll(".history-views button")];
    const offline = document.getElementById("offlineHistory");
    const endpoint = "/api/live/archives";
    const labels = {completed: "已完成", stopped: "已停止", failed: "运行失败"};
    const configurationFields = [
        ["profile", "模型档案"], ["stop_time", "设定时长", "s"], ["speed", "运行倍率", "×"],
        ["command_profile", "激励类型"], ["command_start", "激励开始", "s"],
        ["command_before", "指令初值", "m"], ["command_after", "指令终值", "m"],
        ["command_amplitude", "激励幅值", "m"], ["command_frequency", "激励频率", "Hz"],
        ["command_rate", "斜坡速率", "m/s"], ["command_phase", "激励相位", "rad"],
        ["command_seed", "随机种子"], ["fault_type", "故障类型"],
        ["fault_profile", "故障演化"], ["fault_start", "故障开始", "s"],
        ["fault_end", "故障结束", "s"], ["fault_severity", "故障严重度"],
    ];
    const names = {
        profile: {simscape: "Simscape 对齐档", diagnosis: "诊断扩展档"},
        command_profile: {step: "阶跃", ramp: "斜坡", sine: "正弦", doublet: "双脉冲", multistep: "多阶跃", random: "带限随机"},
        fault_type: {none: "无故障"},
        fault_profile: {step: "阶跃", ramp: "斜坡", exponential: "指数", pulse: "脉冲", intermittent: "间歇"},
    };
    const archiveDate = new Intl.DateTimeFormat("zh-CN", {
        year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit",
        minute: "2-digit", second: "2-digit", hourCycle: "h23",
    });
    let archive = null;
    let times = [];
    let frame = 0;
    let timer = null;
    let listRevision = 0;
    let archiveRevision = 0;

    function stop() {
        clearTimeout(timer);
        timer = null;
        play.textContent = "播放";
    }

    function seek(position) {
        frame = Math.min(Math.max(0, position), times.length - 1);
        const values = archive.frames[frame];
        cursor.value = String(frame);
        const frameText = `第 ${frame + 1} / ${times.length} 帧`;
        time.textContent = `${values.time.toFixed(4)} s`;
        frameLabel.textContent = frameText;
        cursor.setAttribute("aria-valuetext", time.textContent + "，" + frameText);
        previous.disabled = frame === 0;
        next.disabled = frame === times.length - 1;
        for (const chart of charts) {
            for (const series of chart.series) {
                const value = values[series.key];
                if (Number.isFinite(value)) {
                    series.readout.dataset.value = String(value);
                    const shown = value * chart.scale;
                    const decimal = shown && Math.abs(shown) < .001 ? shown.toExponential(2) : shown.toFixed(3);
                    series.output.textContent = `${decimal} ${chart.unit}`;
                } else {
                    delete series.readout.dataset.value;
                    series.output.textContent = "缺测";
                }
            }
            placeMarkers(chart, values);
        }
    }

    function scrub(position) {
        if (!archive) return;
        stop();
        seek(position);
    }

    function tick() {
        if (frame >= times.length - 1) {
            stop();
            return;
        }
        timer = setTimeout(() => {
            seek(frame + 1);
            tick();
        }, Math.max(16, (times[frame + 1] - times[frame]) * 1000));
    }

    function placeMarkers(chart, sample) {
        const axes = chart.axes;
        chart.line.style.display = axes ? "block" : "none";
        if (axes) chart.line.style.left = axes.x(sample.time) + "px";
        for (const {key, marker} of chart.series) {
            const value = sample[key];
            marker.style.display = axes && Number.isFinite(value) ? "block" : "none";
            if (!axes || !Number.isFinite(value)) continue;
            marker.style.left = axes.x(sample.time) + "px";
            marker.style.top = axes.y(value * chart.scale) + "px";
        }
    }

    function axisLimits(chart) {
        let min = Infinity, max = -Infinity;
        for (const sample of archive.frames) {
            for (const {key} of chart.series) {
                if (!Number.isFinite(sample[key])) continue;
                const value = sample[key] * chart.scale;
                min = Math.min(min, value);
                max = Math.max(max, value);
            }
        }
        if (!Number.isFinite(min)) return null;
        const pad = max === min ? Math.max(Math.abs(min) * .05, .005) : (max - min) * .06;
        const targetStep = (max - min + 2 * pad) / 4;
        const power = 10 ** Math.floor(Math.log10(targetStep));
        const step = ([1, 2, 5, 10].find(factor => factor >= targetStep / power) ?? 10) * power;
        return {min: Math.floor((min - pad) / step) * step,
            max: Math.ceil((max + pad) / step) * step, step};
    }

    function paintChart(chart) {
        const {canvas, series, scale} = chart;
        const width = canvas.clientWidth;
        const height = canvas.clientHeight;
        chart.axes = null;
        if (!width || !height) return;
        const ratio = window.devicePixelRatio;
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        const context = canvas.getContext("2d");
        context.scale(ratio, ratio);
        context.font = "11px system-ui";
        context.fillStyle = "#a7b9cb";
        const limits = axisLimits(chart);
        if (!limits) {
            context.fillText("归档无有效采样", 10, 24);
            return;
        }
        const {min, max, step} = limits;
        const precision = Math.max(0, -Math.floor(Math.log10(step)));
        const left = Math.max(38, context.measureText(max.toFixed(precision)).width + 11,
            context.measureText(min.toFixed(precision)).width + 11);
        const right = width - 11;
        const top = 13;
        const bottom = height - 25;
        const start = times[0];
        const duration = times.at(-1) - start;
        const x = stamp => left + (right - left) * ((stamp - start) / (duration || 1));
        const y = value => top + (bottom - top) * (max - value) / (max - min);
        chart.axes = {left, right, x, y};
        context.strokeStyle = "#304459";
        context.textAlign = "right";
        for (let tick = 0; tick <= Math.round((max - min) / step); tick++) {
            const value = min + step * tick;
            const lineY = y(value);
            context.beginPath();
            context.moveTo(left, lineY);
            context.lineTo(right, lineY);
            context.stroke();
            context.fillText(value.toFixed(precision), left - 6, lineY + 3.5);
        }
        context.textAlign = "left";
        context.fillText(start.toFixed(2), left, height - 6);
        if (duration > 0) {
            if (width > 260) {
                context.textAlign = "center";
                context.fillText((start + duration / 2).toFixed(2), (left + right) / 2, height - 6);
            }
            context.textAlign = "right";
            context.fillText(times.at(-1).toFixed(2) + " s", right, height - 6);
        }
        for (const {key, color, dashed} of series) {
            context.strokeStyle = color;
            context.lineWidth = 1.8;
            context.setLineDash(dashed ? [5, 4] : []);
            context.beginPath();
            let continued = false;
            for (const sample of archive.frames) {
                const value = sample[key];
                if (!Number.isFinite(value)) {
                    continued = false;
                    continue;
                }
                const pointX = x(sample.time);
                const pointY = y(value * scale);
                if (continued) context.lineTo(pointX, pointY);
                else context.moveTo(pointX, pointY);
                continued = true;
            }
            context.stroke();
        }
    }

    function paintCharts() {
        if (!archive || player.hidden || !panel.clientWidth) return;
        for (const chart of charts) {
            paintChart(chart);
            placeMarkers(chart, archive.frames[frame]);
        }
    }

    function paintConfiguration(configuration) {
        config.replaceChildren();
        for (const [key, label, unit] of configurationFields) {
            if (configuration[key] === undefined) continue;
            const name = document.createElement("dt");
            name.textContent = label;
            const value = document.createElement("dd");
            const raw = configuration[key];
            value.textContent = key === "fault_end" && raw < 0 ? "持续至结束"
                : [names[key]?.[raw] ?? raw, unit].filter(part => part != null).join(" ");
            config.append(name, value);
        }
    }

    async function open(id) {
        const revision = ++archiveRevision;
        stop();
        archive = null;
        player.hidden = true;
        download.hidden = true;
        if (!id) {
            status.textContent = "选择一条归档开始回放。";
            return;
        }
        status.textContent = "正在读取归档…";
        try {
            const url = endpoint + "/" + encodeURIComponent(id);
            const data = await api(url);
            if (revision !== archiveRevision) return;
            const ticks = data.frames?.map(sample => sample.time);
            if (data.archive_id !== id || !ticks?.length || ticks.some((value, index) =>
                !Number.isFinite(value) || value < 0 || (index > 0 && value <= ticks[index - 1])
            )) throw new Error("归档缺少有效的原始采样");
            archive = data;
            times = ticks;
            cursor.max = String(times.length - 1);
            play.disabled = cursor.disabled = times.length < 2;
            download.href = url;
            download.hidden = false;
            status.textContent = `${labels[data.status] || data.status} · ${times.length} 帧`;
            paintConfiguration(data.configuration ?? {});
            player.hidden = false;
            seek(0);
            requestAnimationFrame(paintCharts);
        } catch (error) {
            if (revision === archiveRevision) status.textContent = "无法读取归档。 " + error.message;
        }
    }

    async function refresh(requested) {
        const revision = ++listRevision;
        try {
            const {archives, records = []} = await api(endpoint);
            if (revision !== listRevision) return;
            const selected = requested || picker.value;
            const dates = new Map(records.map(record => [record.archive_id, record.sealed_at_ms]));
            picker.replaceChildren();
            for (const id of archives) {
                const sealedAt = dates.get(id);
                const label = Number.isFinite(sealedAt) ? archiveDate.format(sealedAt) + " · " + id.slice(0, 8) : id;
                picker.add(new Option(label, id));
            }
            picker.disabled = !archives.length;
            if (!archives.length) {
                picker.add(new Option("暂无实时归档", ""));
                await open("");
                status.textContent = "实时仿真结束后，在这里查看归档曲线。";
            } else {
                picker.value = archives.includes(selected) ? selected : archives[0];
                if (requested || archive?.archive_id !== picker.value) await open(picker.value);
                else requestAnimationFrame(paintCharts);
            }
        } catch (error) {
            if (revision === listRevision) status.textContent = "无法读取归档列表。 " + error.message;
        }
    }

    for (const chart of charts) {
        const {canvas} = chart;
        canvas.addEventListener("click", event => {
            if (!archive || !chart.axes) return;
            const bounds = canvas.getBoundingClientRect();
            const {left, right} = chart.axes;
            const fraction = Math.max(0, Math.min(1, (event.clientX - bounds.left - left) / (right - left)));
            const target = times[0] + fraction * (times.at(-1) - times[0]);
            const closest = times.reduce((best, value, index) =>
                Math.abs(value - target) < Math.abs(times[best] - target) ? index : best, 0);
            scrub(closest);
        });
    }
    function selectHistory(view) {
        const liveSelected = view === panel.id;
        panel.hidden = !liveSelected;
        offline.hidden = liveSelected;
        for (const button of historyViews) button.setAttribute("aria-pressed", String(button.getAttribute("aria-controls") === view));
        if (!liveSelected) stop();
    }
    for (const button of historyViews) {
        button.addEventListener("click", () => {
            const view = button.getAttribute("aria-controls");
            selectHistory(view);
            if (view === panel.id) refresh();
        });
    }
    for (const button of plotSwitch) {
        button.addEventListener("click", () => {
            const view = button.getAttribute("aria-controls");
            for (const item of plotSwitch) item.setAttribute("aria-pressed", String(item === button));
            for (const chart of charts) chart.card.dataset.active = String(chart.card.id === view);
            requestAnimationFrame(paintCharts);
        });
    }
    new ResizeObserver(paintCharts).observe(panel);
    picker.addEventListener("change", () => open(picker.value));
    cursor.addEventListener("input", () => scrub(Number(cursor.value)));
    previous.addEventListener("click", () => scrub(frame - 1));
    next.addEventListener("click", () => scrub(frame + 1));
    play.addEventListener("click", () => {
        if (timer !== null) {
            stop();
            return;
        }
        if (frame === times.length - 1) seek(0);
        play.textContent = "暂停";
        tick();
    });
    history.addEventListener("click", () => { if (!panel.hidden) refresh(); });
    document.getElementById("liveReplayRefresh").addEventListener("click", () => refresh());
    document.getElementById("liveArchive").addEventListener("click", async event => {
        const id = event.currentTarget.dataset.archiveId;
        if (!id) return;
        event.preventDefault();
        document.getElementById("configModalClose").click();
        selectHistory(panel.id);
        history.click();
        await refresh(id);
        picker.focus();
    });
})();
