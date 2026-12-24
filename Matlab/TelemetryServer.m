classdef TelemetryServer < handle
    % Telemetri sunucusundaki kayitlari tablo olarak tutar.
    % start_data() ile olusturulur. server.data tum tablo (en yeni satir en altta),
    % server.speed, server.bat gibi alanlar son satirin degeridir.

    properties
        sourceMode string = "server"            % "server" | "json"
        intervalSec double = 5
        target string = "http://127.0.0.1:1945"
        mode string = "once"                    % "once" | "loop"
        limit double = 1000                     % en yeni kac satir
        sinceIso string = ""                    % bos degilse bu zamandan sonrasi
        untilIso string = ""
        src string = ""                         % "live", "sim" ya da bos (hepsi)
    end

    properties (SetAccess = private)
        data table = table()
        lastUpdated datetime = NaT
    end

    properties (Access = private)
        tm = []
    end

    properties (Dependent)
        t, speed, lat, lon, alt
        ax, ay, az, gx, gy, gz
        volt, amp, watt, wh, bat
    end

    methods
        function obj = TelemetryServer(sourceMode, intervalSec, target, mode)
            if nargin >= 1, obj.sourceMode = sourceMode; end
            if nargin >= 2, obj.intervalSec = intervalSec; end
            if nargin >= 3, obj.target = target; end
            if nargin >= 4, obj.mode = mode; end
        end

        function start(obj)
            obj.stop();     % iki kere cagrilirsa eski timer kalmasin
            obj.refresh();
            if obj.mode == "loop"
                obj.tm = timer('ExecutionMode', 'fixedSpacing', ...
                    'Period', max(obj.intervalSec, 0.1), ...
                    'StartDelay', max(obj.intervalSec, 0.1), ...
                    'TimerFcn', @(~, ~) obj.safeRefresh());
                start(obj.tm);
            end
        end

        function stop(obj)
            if ~isempty(obj.tm) && isvalid(obj.tm)
                stop(obj.tm);
                delete(obj.tm);
            end
            obj.tm = [];
        end

        function delete(obj)
            obj.stop();
        end

        function refresh(obj)
            switch obj.sourceMode
                case "server"
                    S = obj.readServer();
                case "json"
                    S = jsondecode(fileread(obj.target));
                otherwise
                    error('sourceMode "server" ya da "json" olmali');
            end
            if ~isfield(S, 'ok') || ~S.ok
                error('Telemetri verisi gecersiz (ok = false)');
            end
            obj.data = TelemetryServer.toTable(S.rows);
            obj.lastUpdated = datetime('now');
        end

        function v = get.t(obj),     v = obj.last('tmp'); end
        function v = get.speed(obj), v = obj.last('spd'); end
        function v = get.lat(obj),   v = obj.last('lat'); end
        function v = get.lon(obj),   v = obj.last('lon'); end
        function v = get.alt(obj),   v = obj.last('alt'); end
        function v = get.ax(obj),    v = obj.last('ax'); end
        function v = get.ay(obj),    v = obj.last('ay'); end
        function v = get.az(obj),    v = obj.last('az'); end
        function v = get.gx(obj),    v = obj.last('gx'); end
        function v = get.gy(obj),    v = obj.last('gy'); end
        function v = get.gz(obj),    v = obj.last('gz'); end
        function v = get.volt(obj),  v = obj.last('v'); end
        function v = get.amp(obj),   v = obj.last('i'); end
        function v = get.watt(obj),  v = obj.last('w'); end
        function v = get.wh(obj),    v = obj.last('wh'); end
        function v = get.bat(obj),   v = obj.last('bat'); end
    end

    methods (Access = private)
        function safeRefresh(obj)
            % Baglanti bir an koparsa timer durmasin
            try
                obj.refresh();
            catch ME
                warning('Telemetri yenilenemedi: %s', ME.message);
            end
        end

        function S = readServer(obj)
            url = [regexprep(char(obj.target), '/+$', '') '/api/v1/telemetry'];
            % En yeni satirlar gelsin diye ters sirada isteniyor, toTable tekrar duzeltiyor
            params = {'limit', obj.limit, 'order', 'desc'};
            if strlength(obj.sinceIso) > 0, params = [params, {'since', char(obj.sinceIso)}]; end
            if strlength(obj.untilIso) > 0, params = [params, {'until', char(obj.untilIso)}]; end
            if strlength(obj.src) > 0,      params = [params, {'src', char(obj.src)}]; end
            S = webread(url, params{:}, weboptions('Timeout', 10, 'ContentType', 'json'));
        end

        function v = last(obj, name)
            v = NaN;
            if ~isempty(obj.data) && ismember(name, obj.data.Properties.VariableNames)
                v = obj.data.(name)(end);
            end
        end
    end

    methods (Static, Access = private)
        function T = toTable(rows)
            T = table();
            if isempty(rows), return; end

            T = struct2table(rows, 'AsArray', true);
            for name = T.Properties.VariableNames
                col = T.(name{1});
                % null gelen sayilar jsondecode'dan [] cikiyor ve sutunu cell yapiyor
                if iscell(col) && ~any(cellfun(@ischar, col))
                    col(cellfun(@isempty, col)) = {NaN};
                    T.(name{1}) = cell2mat(col);
                end
            end
            if ismember('received_at', T.Properties.VariableNames)
                T.received_at = datetime(T.received_at, ...
                    'InputFormat', 'yyyy-MM-dd''T''HH:mm:ss.SSS''Z''', 'TimeZone', 'UTC');
            end
            if ismember('id', T.Properties.VariableNames)
                T = sortrows(T, 'id');
            end
        end
    end
end
