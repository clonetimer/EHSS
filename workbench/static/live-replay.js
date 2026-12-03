(() => {
    const panel = document.getElementById("liveReplay");
    const picker = document.getElementById("liveReplayPicker");
    const status = document.getElementById("liveReplayStatus");
    const player = document.getElementById("liveReplayPlayer");
    const cursor = document.getElementById("liveReplayCursor");
    const time = document.getElementById("liveReplayTime");
    const previous = document.getElementById("liveReplayPrevious");
    const next = document.getElementById("liveReplayNext");
    const play = document.getElementById("liveReplayPlay");
    const download = document.getElementById("liveReplayDownload");
    const config = document.getElementById("liveReplayConfiguration");
    const charts = [...panel.querySelectorAll("[data-channel]")];
    const history = document.querySelector('[data-tab="historyTab"]');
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
        fault_profile: {step: "阶跃", ramp: "斜坡", exponential: "指数"},
    };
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
        const description = `${values.time.toFixed(4)} s · 第 ${frame + 1} / ${times.length} 帧`;
        time.textContent = description;
        cursor.setAttribute("aria-valuetext", description);
        previous.disabled = frame === 0;
        next.disabled = frame === times.length - 1;
        const fraction = values.time / (times.at(-1) || 1);
        for (const card of charts) {
            const value = values[card.dataset.channel];
            if (Number.isFinite(value)) card.dataset.value = String(value);
            else delete card.dataset.value;
            card.querySelector("output").textContent = Number.isFinite(value)
                ? `${fmt(value)} ${card.dataset.unit}` : "缺测";
            card.querySelector("i").style.left = `calc(48px + (100% - 58px) * ${fraction})`;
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

    function paintCharts() {
        if (!archive || player.hidden || !panel.clientWidth) return;
        for (const card of charts) {
            const values = archive.frames.map(sample => sample[card.dataset.channel] ?? null);
            drawChart(card.querySelector("canvas"), times, values, card.dataset.color);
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
            const {archives} = await api(endpoint);
            if (revision !== listRevision) return;
            const selected = requested || picker.value;
            picker.replaceChildren(new Option("选择归档", ""));
            for (const id of archives) picker.add(new Option(id, id));
            picker.disabled = !archives.length;
            picker.value = archives.includes(selected) ? selected : "";
            if (!archives.length) {
                await open("");
                status.textContent = "暂无已封存的实时仿真。";
            } else if (requested || archive?.archive_id !== picker.value) {
                await open(picker.value);
            } else {
                requestAnimationFrame(paintCharts);
            }
        } catch (error) {
            if (revision === listRevision) status.textContent = "无法读取归档列表。 " + error.message;
        }
    }

    for (const card of charts) {
        const canvas = card.querySelector("canvas");
        canvas.addEventListener("click", event => {
            if (!archive) return;
            const bounds = canvas.getBoundingClientRect();
            const fraction = Math.max(0, Math.min(1, (event.clientX - bounds.left - 48) / (bounds.width - 58)));
            const target = fraction * times.at(-1);
            const closest = times.reduce((best, value, index) =>
                Math.abs(value - target) < Math.abs(times[best] - target) ? index : best, 0);
            scrub(closest);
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
    history.addEventListener("click", () => refresh());
    document.getElementById("liveReplayRefresh").addEventListener("click", () => refresh());
    document.getElementById("liveArchive").addEventListener("click", async event => {
        const id = event.currentTarget.dataset.archiveId;
        if (!id) return;
        event.preventDefault();
        document.getElementById("configModalClose").click();
        history.click();
        await refresh(id);
        picker.focus();
    });
})();
