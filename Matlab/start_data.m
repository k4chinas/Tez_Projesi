function server = start_data(sourceMode, intervalSec, target, mode)
% START_DATA  Telemetri okumayi tek satirda baslatir.
%   server = start_data("server", 5, "http://192.168.1.100:1945", "loop");
%   hiz = server.speed;
%   server.stop()
%
% sourceMode  : "server" ya da "json" (kaydedilmis dosya)
% intervalSec : loop modunda yenileme araligi (sn)
% target      : sunucu adresi ya da json dosyasinin yolu
% mode        : "once" ya da "loop"

if nargin < 1 || isempty(sourceMode),  sourceMode = "server"; end
if nargin < 2 || isempty(intervalSec), intervalSec = 5; end
if nargin < 3 || isempty(target),      target = "http://127.0.0.1:1945"; end
if nargin < 4 || isempty(mode),        mode = "once"; end

server = TelemetryServer(sourceMode, intervalSec, target, mode);
server.start();
end
