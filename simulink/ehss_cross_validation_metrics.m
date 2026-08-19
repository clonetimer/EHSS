function [summaryTable,windowTable,aligned] = ...
    ehss_cross_validation_metrics(nlState,tlState,P)
%EHSS_CROSS_VALIDATION_METRICS Compare reduced and Thermal Liquid states.
%   Both input timeseries must contain columns [x v pA pB].

validateattributes(nlState,{'timeseries'},{'scalar'});
validateattributes(tlState,{'timeseries'},{'scalar'});
nlRaw = timeseries_matrix(nlState);
tlRaw = timeseries_matrix(tlState);
if size(nlRaw,2) < 4 || size(tlRaw,2) < 4
    error('ehss:InvalidStateOutput', ...
        'State outputs must contain at least [x v pA pB].');
end

dt = P.cross_validation.sample_time;
t0 = max(nlState.Time(1),tlState.Time(1));
tf = min(nlState.Time(end),tlState.Time(end));
if tf <= t0
    error('ehss:NoOverlappingTime','The two simulations do not overlap.');
end
time = (ceil(t0/dt)*dt:dt:floor(tf/dt)*dt)';
nl = resample_state(nlState,time);
tl = resample_state(tlState,time);
errorData = tl-nl;

signals = {'位置','速度','A腔压力','B腔压力'};
units = {'m','m/s','Pa','Pa'};
normalizers = [ ...
    P.cross_validation.position_full_scale, ...
    max(max(abs(tl(:,2))),1e-6), ...
    max(max(tl(:,3))-min(tl(:,3)),1e5), ...
    max(max(tl(:,4))-min(tl(:,4)),1e5)];
rows = cell(numel(signals),10);
for k = 1:numel(signals)
    e = errorData(:,k);
    rows(k,:) = {signals{k},units{k},sqrt(mean(e.^2)), ...
        mean(abs(e)),max(abs(e)),mean(e), ...
        sqrt(mean(e.^2))/normalizers(k), ...
        local_correlation(nl(:,k),tl(:,k)), ...
        nl(end,k),tl(end,k)};
end
summaryTable = cell2table(rows,'VariableNames',{ ...
    '信号','单位','均方根误差','平均绝对误差','最大绝对误差', ...
    '平均偏差_TL减降阶','归一化均方根误差','相关系数', ...
    '降阶模型终值','ThermalLiquid终值'});

windows = {
    '指令响应',P.test.command_time,P.test.supply_time
    '供压变化',P.test.supply_time,P.test.temperature_time
    '温度变化',P.test.temperature_time,P.test.load_time
    '负载变化',P.test.load_time,P.sim.stop_time};
windowRows = cell(size(windows,1)*3,8);
r = 0;
for w = 1:size(windows,1)
    mask = time >= windows{w,2} & time < windows{w,3};
    if w == size(windows,1)
        mask = time >= windows{w,2} & time <= windows{w,3};
    end
    for k = [1 3 4]
        r = r+1;
        e = errorData(mask,k);
        referenceRange = max(max(tl(mask,k))-min(tl(mask,k)), ...
            normalizers(k)*1e-6);
        windowRows(r,:) = {windows{w,1},windows{w,2},windows{w,3}, ...
            signals{k},sqrt(mean(e.^2)),mean(abs(e)),max(abs(e)), ...
            sqrt(mean(e.^2))/referenceRange};
    end
end
windowTable = cell2table(windowRows,'VariableNames',{ ...
    '工况窗口','开始时间_s','结束时间_s','信号', ...
    '均方根误差','平均绝对误差','最大绝对误差','窗口归一化均方根误差'});

aligned.time = time;
aligned.reduced = nl;
aligned.thermal_liquid = tl;
aligned.error_tl_minus_reduced = errorData;
aligned.signal_names = signals;
aligned.units = units;
aligned.reduced_step = step_characteristics(time,nl(:,1),P);
aligned.thermal_liquid_step = step_characteristics(time,tl(:,1),P);
end

function data = resample_state(ts,time)
[tUnique,ia] = unique(double(ts.Time(:)),'stable');
raw = timeseries_matrix(ts);
raw = raw(ia,:);
data = interp1(tUnique,raw,time,'linear','extrap');
end

function raw = timeseries_matrix(ts)
nTime = numel(ts.Time);
raw = squeeze(double(ts.Data));
if isvector(raw)
    raw = raw(:);
end
if size(raw,1) ~= nTime && size(raw,2) == nTime
    raw = raw.';
end
if size(raw,1) ~= nTime
    raw = reshape(double(ts.Data),nTime,[]);
end
end

function r = local_correlation(a,b)
a = a(:); b = b(:);
if std(a) < eps || std(b) < eps
    r = NaN;
else
    C = corrcoef(a,b);
    r = C(1,2);
end
end

function metrics = step_characteristics(time,y,P)
preMask = time < P.test.command_time;
if any(preMask)
    y0 = mean(y(preMask));
else
    y0 = y(1);
end
target = P.test.command_after;
amplitude = target-y0;
responseWindow = time >= P.test.command_time & ...
    time < P.test.supply_time;
indices = find(responseWindow);
metrics.initial = y0;
metrics.target = target;
metrics.final = y(end);
metrics.rise_time_10_90 = NaN;
metrics.settling_time_2pct = NaN;
metrics.overshoot_percent = NaN;
if isempty(indices)
    return
end
metrics.final = y(indices(end));
if abs(amplitude) < eps
    return
end
response = (y-y0)/amplitude;
t10 = first_crossing(time,response,responseWindow,0.10);
t90 = first_crossing(time,response,responseWindow,0.90);
if ~isnan(t10) && ~isnan(t90)
    metrics.rise_time_10_90 = t90-t10;
end
if amplitude > 0
    peak = max(y(indices));
    metrics.overshoot_percent = max(0,(peak-target)/abs(amplitude)*100);
else
    peak = min(y(indices));
    metrics.overshoot_percent = max(0,(target-peak)/abs(amplitude)*100);
end
band = 0.02*abs(amplitude);
for q = 1:numel(indices)
    k = indices(q);
    if all(abs(y(indices(q:end))-target) <= band)
        metrics.settling_time_2pct = time(k)-P.test.command_time;
        break
    end
end
end

function t = first_crossing(time,response,mask,level)
idx = find(mask & response >= level,1);
if isempty(idx)
    t = NaN;
else
    t = time(idx);
end
end
