% Ortak parametreler. Diger scriptlerin basinda calistirilir.
global params;
params.m_veh = 110;                              % kg, surucu dahil
params.v_limit = 35 / 3.6;                       % m/s
params.start_coord = [50.5292755, 18.0960175];   % baslangic cizgisi [enlem, boylam]

tezKlasoru = fullfile(fileparts(mfilename('fullpath')), '..', 'Tez_Strateji');
for dosya = ["track_data.mat", "vehicle_data.mat"]
    yol = fullfile(tezKlasoru, dosya);
    if isfile(yol)
        load(yol);
        fprintf('%s yuklendi\n', dosya);
    else
        warning('%s bulunamadi', yol);
    end
end
