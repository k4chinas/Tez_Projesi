% Ornek kullanim: hiz siniri asilinca uyari verir
clear; clc;

ADRES     = "http://127.0.0.1:1945";
HIZ_LIMIT = 20;     % km/h
SURE      = 30;     % s

server = start_data("server", 1, ADRES, "loop");
kapat = onCleanup(@() server.stop());   % Ctrl+C ile cikilirsa da timer kapansin

tic;
while toc < SURE
    fprintf('hiz = %.1f km/h | sicaklik = %.1f C | batarya = %.0f\n', ...
        server.speed, server.t, server.bat);
    if server.speed > HIZ_LIMIT
        warning('Hiz siniri asildi: %.1f km/h', server.speed);
    end
    pause(1);
end

disp(tail(server.data, 5));
