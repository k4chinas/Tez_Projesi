function t = MATLAB_Strategy_Integration(adres)
% Aracin pistteki yerini bulur, o noktanin hedef hiz ve enerjisini sunucuya yollar.
%   t = MATLAB_Strategy_Integration("http://127.0.0.1:1945");
%   stop(t); delete(t);
% Tez_Strateji klasorundeki track_data.mat ve rl_result.mat dosyalarini kullanir.

if nargin < 1, adres = "http://127.0.0.1:1945"; end
adres = regexprep(char(adres), '/+$', '');

TUR_SAYISI = 11;
TUR_WH     = 6.5;    % bir tur icin ayrilan enerji, araca gore degistirin
PIST_DISI  = 50;     % m, GPS bundan uzaksa olcum atlanir

klasor = fullfile(fileparts(mfilename('fullpath')), '..', 'Tez_Strateji');
pist = load(fullfile(klasor, 'track_data.mat'), 's', 'lat', 'lon');
plan = load(fullfile(klasor, 'rl_result.mat'), 's', 'v_kmh', 'P_fc', 'dt', 'mode');

pistBoyu = pist.s(end);
planYer  = plan.s(:) / plan.s(end) * pistBoyu;
% Turun basindan o noktaya kadar harcanmasi gereken enerjinin orani
planEnerji = cumsum(plan.P_fc(:) .* plan.dt(:));
planEnerji = planEnerji / planEnerji(end);

okuma  = weboptions('Timeout', 5);
yazma  = weboptions('Timeout', 5, 'MediaType', 'application/json');
durum  = ilkDurum();
kosu   = -1;

eski = timerfindall('Tag', 'strateji');
if ~isempty(eski)
    stop(eski);
    delete(eski);
end
t = timer('Tag', 'strateji', 'ExecutionMode', 'fixedSpacing', 'Period', 1, ...
    'TimerFcn', @(~, ~) adim());
start(t);
disp('Strateji hesabi basladi. Durdurmak icin: stop(t); delete(t);');

    function d = ilkDurum()
        d = struct('tur', 0, 'yarim', false, 'basWh', NaN, 'turWh', NaN, ...
            'wh', NaN, 'atlanan', 0, 'sonId', -1, 'lat', NaN, 'lon', NaN, 'yon', 0);
    end

    function adim()
        try
            st = webread([adres '/api/v1/status'], okuma);
            if ~st.active
                if durum.tur > 0, disp('Veri kesildi, turlar sifirlandi'); end
                durum = ilkDurum();
                return;
            end
            if st.run ~= kosu       % simulasyon bastan baslatilmis
                kosu = st.run;
                durum = ilkDurum();
            end
            if st.running, kaynak = 'sim'; else, kaynak = 'live'; end
            cevap = webread([adres '/api/v1/telemetry'], ...
                'limit', 1, 'order', 'desc', 'src', kaynak, okuma);
            if isempty(cevap.rows), return; end
            hesapla(cevap.rows(1));
        catch ME
            fprintf('[%s] Hata: %s\n', char(datetime('now', 'Format', 'HH:mm:ss')), ME.message);
        end
    end

    function hesapla(r)
        if r.id == durum.sonId || isempty(r.lat) || isempty(r.lon) || r.lat == 0
            return;
        end
        durum.sonId = r.id;

        % Kayitlarda Wh arada bir 0 ya da cok buyuk geliyor. 1 saniyede 1 Wh harcanamaz,
        % sicrama ust uste 5 kere gelirse sayac gercekten degismistir.
        wh = sayi(r.wh);
        if ~isnan(durum.wh) && ~(abs(wh - durum.wh) < 1) && durum.atlanan < 5
            durum.atlanan = durum.atlanan + 1;
            wh = durum.wh;
        else
            durum.atlanan = 0;
            durum.wh = wh;
        end

        [uzaklik, k] = min(mesafe(r.lat, r.lon, pist.lat, pist.lon));
        if uzaklik > PIST_DISI
            return;
        end
        yer = pist.s(k);

        if durum.tur == 0
            durum.tur = 1;
            durum.basWh = wh;
            durum.turWh = wh;
        elseif yer > 0.3 * pistBoyu && yer < 0.7 * pistBoyu
            durum.yarim = true;
        elseif durum.yarim && yer < 0.2 * pistBoyu
            % Pistin ortasini gorup basa dondu. Cizgide duran aracta GPS oynasa da tur artmaz.
            durum.yarim = false;
            durum.tur = durum.tur + 1;
            durum.turWh = wh;
        end
        tur = durum.tur;

        % Yon acisi, arac hareket ettiyse
        if ~isnan(durum.lat) && mesafe(r.lat, r.lon, durum.lat, durum.lon) > 0.5
            durum.yon = mod(atan2d(cosd(r.lat) * (r.lon - durum.lon), r.lat - durum.lat), 360);
        end
        durum.lat = r.lat;
        durum.lon = r.lon;

        hedefHiz = interp1(planYer, plan.v_kmh(:), yer);
        hedefWh  = durum.basWh + TUR_WH * (tur - 1 + interp1(planYer, planEnerji, yer));
        if interp1(planYer, plan.mode(:), yer, 'nearest') > 0.5
            eylem = 'GAZLA (Burn)';
        else
            eylem = 'SUZUL (Coast)';
        end

        veri = struct('speed', sayi(r.spd), 'targetSpeed', hedefHiz, ...
            'wh', wh, 'targetWh', hedefWh, 'whThisLap', wh - durum.turWh, ...
            'watt', sayi(r.w), 'voltage', sayi(r.v), 'current', sayi(r.i), ...
            'bat', sayi(r.bat), 'tmp', sayi(r.tmp), 'alt', sayi(r.alt), ...
            'lat', r.lat, 'lon', r.lon, 'angle', durum.yon, ...
            'lap', sprintf('%d/%d', tur, TUR_SAYISI), ...
            'distance', (tur - 1) * pistBoyu + yer, 'eylem', eylem);
        webwrite([adres '/api/v1/strategy'], veri, yazma);

        fprintf('Tur %s | %4.0f m | %4.1f -> %4.1f km/h | %5.2f / %5.2f Wh | %s\n', ...
            veri.lap, yer, veri.speed, hedefHiz, wh, hedefWh, eylem);
    end
end

function v = sayi(x)
% null gelen alan [] oluyor
if isempty(x), v = NaN; else, v = double(x); end
end

function d = mesafe(lat1, lon1, lat2, lon2)
% Kisa mesafede duz kabul etmek yetiyor (m)
d = 6371000 * hypot(deg2rad(lat2 - lat1), deg2rad(lon2 - lon1) .* cosd(lat1));
end
