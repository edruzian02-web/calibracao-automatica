import os
import shutil
import subprocess
import time
import pandas as pd
import numpy as np
import random
from datetime import datetime

# ============================================================
# AUTO-CALIBRAÇÃO HYDRO-BID - VERSÃO 4
# Esta versão abre o Hydro-BID gráfico, clica automaticamente em "Execute",
# espera o CSV ser gerado, fecha o Hydro-BID e passa para a próxima simulação.
# ============================================================

# IMPORTANTE:
# Antes de rodar, instale o pyautogui uma única vez no terminal:
# pip install pyautogui

try:
    import pyautogui
except ImportError:
    print("ERRO: pyautogui não está instalado.")
    print("No terminal, rode: pip install pyautogui")
    raise

# =========================
# CAMINHOS
# =========================
HYDROBID_DIR = r"C:\Users\Eliana\OneDrive\Desktop\HydroBID3.0\Hydro_BID_BHRSM"
SETTINGS_FILE = "settings.txt"
HYDROBID_JAR = "HydroBID-2.3.jar"
SIMULATED_FILE = r"Out\CALIB_2000_2010\BHRSM-Monthly.csv"

# Comece com 5 para testar. Depois aumente para 100, 300 ou 500.
N_SIMULATIONS = 5

TIMEOUT_PER_RUN = 600
DELETE_OLD_OUTPUT = True

# Coordenadas do botão Execute no seu print.
# Se o botão estiver no mesmo lugar, deve funcionar.
CLICK_EXECUTE_X = 132
CLICK_EXECUTE_Y = 92

# Tempo para o Hydro-BID abrir antes do clique
WAIT_OPEN_SECONDS = 10

# Pausa depois de fechar o Java
SLEEP_AFTER_KILL = 8

random.seed(42)
np.random.seed(42)

FIXED_SETTINGS = {
    "startdate": "01/01/2000",
    "enddate": "31/12/2010",
    "projectName": "CALIB_2000_2010",
    "warmUpYears": "1",
    "runname": "BHRSM",
    "useRchAdj": "false",
    "useprecipitationmultipliers": "true",
}

PARAM_RANGES = {
    "curveNumber": (0.868, 0.878),
    "awc": (1.16, 1.32),
    "rcoefficient": (0.0120, 0.0148),
    "seepage": (0.0090, 0.0125),
    "growSeasonETCoverFactor": (1.000, 1.030),
    "dormatSeasonETFactor": (0.930, 0.960),
}

FDC_EXCEEDANCE = np.array([5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 95])
FDC_WEIGHTS = np.array([0.4, 0.5, 0.7, 0.9, 1.2, 1.4, 1.6, 1.8, 2.0, 2.3, 2.5])
FDC_WEIGHTS = FDC_WEIGHTS / FDC_WEIGHTS.sum()
EPS = 0.01


def matar_java():
    subprocess.run(
        "taskkill /F /IM java.exe",
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )


def calcular_nse(obs, sim):
    den = np.sum((obs - np.mean(obs)) ** 2)
    if den == 0:
        return -9999
    return 1 - np.sum((obs - sim) ** 2) / den


def calcular_log_nse(obs, sim):
    obs_log = np.log(obs + EPS)
    sim_log = np.log(sim + EPS)
    den = np.sum((obs_log - np.mean(obs_log)) ** 2)
    if den == 0:
        return -9999
    return 1 - np.sum((obs_log - sim_log) ** 2) / den


def calcular_pbias(obs, sim):
    if np.sum(obs) == 0:
        return -9999
    return 100 * np.sum(sim - obs) / np.sum(obs)


def calcular_correlacao(obs, sim):
    if len(obs) < 2:
        return 0
    r = np.corrcoef(obs, sim)[0, 1]
    return 0 if np.isnan(r) else r


def fdc_values(series, exceedance_percent):
    x = np.asarray(series, dtype=float)
    x = x[np.isfinite(x)]
    x = x[x >= 0]
    if len(x) == 0:
        return np.full(len(exceedance_percent), np.nan)
    return np.percentile(x, 100 - exceedance_percent)


def calcular_fdc_rmse_log(obs, sim):
    q_obs = fdc_values(obs, FDC_EXCEEDANCE)
    q_sim = fdc_values(sim, FDC_EXCEEDANCE)
    log_diff = np.log(q_sim + EPS) - np.log(q_obs + EPS)
    rmse_log = np.sqrt(np.sum(FDC_WEIGHTS * (log_diff ** 2)))
    erros_percentuais = 100 * (q_sim - q_obs) / (q_obs + EPS)
    return rmse_log, q_obs, q_sim, erros_percentuais


def calcular_score_final(obs, sim):
    obs = np.asarray(obs, dtype=float)
    sim = np.asarray(sim, dtype=float)

    nse = calcular_nse(obs, sim)
    log_nse = calcular_log_nse(obs, sim)
    pbias = calcular_pbias(obs, sim)
    r = calcular_correlacao(obs, sim)

    fdc_rmse, q_obs, q_sim, fdc_err = calcular_fdc_rmse_log(obs, sim)

    q90_obs, q95_obs = q_obs[-2], q_obs[-1]
    q90_sim, q95_sim = q_sim[-2], q_sim[-1]

    pbias_penalty = abs(pbias) / 100
    nse_penalty = max(0, 1 - nse)
    log_nse_penalty = max(0, 1 - log_nse)

    erro_q90 = abs(q90_sim - q90_obs) / (q90_obs + EPS)
    erro_q95 = abs(q95_sim - q95_obs) / (q95_obs + EPS)

    idx_low_mid = [4, 5, 6, 7, 8, 9, 10]
    erro_q40_q95 = np.mean([
        abs(q_sim[j] - q_obs[j]) / (q_obs[j] + EPS)
        for j in idx_low_mid
    ])

    penalizacao_q95_extrema = 0
    if q95_sim < 0.50 * q95_obs:
        penalizacao_q95_extrema += 0.50
    if q95_sim > 1.50 * q95_obs:
        penalizacao_q95_extrema += 0.50

    loss = (
        0.30 * fdc_rmse +
        0.10 * pbias_penalty +
        0.10 * nse_penalty +
        0.10 * log_nse_penalty +
        0.18 * erro_q40_q95 +
        0.12 * erro_q90 +
        0.15 * erro_q95 +
        penalizacao_q95_extrema
    )

    score = -loss

    metricas = {
        "Score_Final": score,
        "FDC_RMSE_Log": fdc_rmse,
        "NSE": nse,
        "Log_NSE": log_nse,
        "PBIAS_percent": pbias,
        "Correlacao_R": r,
        "Q5_obs": q_obs[0],
        "Q5_sim": q_sim[0],
        "Q50_obs": q_obs[5],
        "Q50_sim": q_sim[5],
        "Q90_obs": q90_obs,
        "Q90_sim": q90_sim,
        "Q95_obs": q95_obs,
        "Q95_sim": q95_sim,
        "Erro_Q90_percent": 100 * (q90_sim - q90_obs) / (q90_obs + EPS),
        "Erro_Q95_percent": 100 * (q95_sim - q95_obs) / (q95_obs + EPS),
        "Erro_rel_Q40_Q95": erro_q40_q95,
    }

    for p, erro in zip(FDC_EXCEEDANCE, fdc_err):
        metricas[f"Erro_Q{p}_percent"] = erro

    return metricas


def detectar_colunas(df):
    cols = list(df.columns)
    sim_keywords = ["simulado", "simulada", "simul", "modelado", "modeled", "model"]
    obs_keywords = ["observado", "observada", "observed", "obs"]

    col_sim = None
    col_obs = None

    for c in cols:
        c_low = str(c).lower()
        if col_sim is None and any(k in c_low for k in sim_keywords):
            col_sim = c
        if col_obs is None and any(k in c_low for k in obs_keywords):
            col_obs = c

    if col_sim is None or col_obs is None:
        raise ValueError(f"Não encontrei colunas de observado/simulado. Colunas: {cols}")

    return col_obs, col_sim


def ler_saida_hydrobid(path_csv):
    if not os.path.exists(path_csv):
        raise FileNotFoundError(f"Arquivo de saída não encontrado: {path_csv}")

    df = pd.read_csv(path_csv, sep=None, engine="python", encoding="latin1")
    col_obs, col_sim = detectar_colunas(df)

    df[col_obs] = pd.to_numeric(df[col_obs], errors="coerce")
    df[col_sim] = pd.to_numeric(df[col_sim], errors="coerce")

    df_valid = df.dropna(subset=[col_obs, col_sim]).copy()
    df_valid = df_valid[(df_valid[col_obs] >= 0) & (df_valid[col_sim] >= 0)]

    if len(df_valid) == 0:
        raise ValueError("Não há dados válidos de observado e simulado.")

    return df_valid[col_obs].values, df_valid[col_sim].values


def update_settings(settings_path, params):
    with open(settings_path, "r", encoding="utf-8", errors="ignore") as f:
        linhas = f.readlines()

    with open(settings_path, "w", encoding="utf-8") as f:
        for linha in linhas:
            linha_strip = linha.strip()
            modificada = False

            for param_name, param_value in params.items():
                if linha_strip.startswith(f"{param_name}="):
                    valor_str = f"{param_value:.6f}".rstrip("0").rstrip(".")
                    f.write(f"{param_name}={valor_str}\n")
                    modificada = True
                    break

            if modificada:
                continue

            chave = linha.split("=")[0].strip() if "=" in linha else None
            if chave in FIXED_SETTINGS:
                f.write(f"{chave}={FIXED_SETTINGS[chave]}\n")
                continue

            if "PRECIPMULTmonthAdjustment=" in linha:
                chave_prec = linha.split("=")[0]
                f.write(f"{chave_prec}=1.0\n")
                continue

            f.write(linha)


def preparar_settings(settings_path):
    update_settings(settings_path, {})


def arquivo_estavel(path, segundos_estavel=8, intervalo=2):
    if not os.path.exists(path):
        return False

    tamanho_anterior = -1
    tempo_estavel = 0

    while tempo_estavel < segundos_estavel:
        if not os.path.exists(path):
            return False

        tamanho_atual = os.path.getsize(path)

        if tamanho_atual > 0 and tamanho_atual == tamanho_anterior:
            tempo_estavel += intervalo
        else:
            tempo_estavel = 0
            tamanho_anterior = tamanho_atual

        time.sleep(intervalo)

    return True


def rodar_hydrobid_com_clique(comando, simulated_file, timeout=600):
    output_dir = os.path.dirname(simulated_file)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    matar_java()
    time.sleep(SLEEP_AFTER_KILL)

    if DELETE_OLD_OUTPUT and os.path.exists(simulated_file):
        try:
            os.remove(simulated_file)
        except PermissionError:
            print("  Aviso: não consegui apagar o CSV antigo. Feche Excel/Hydro-BID.")
            return False

    processo = subprocess.Popen(
        comando,
        shell=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

    time.sleep(WAIT_OPEN_SECONDS)

    # Clica no botão Execute.
    # Não mexa o mouse/teclado durante o clique.
    pyautogui.click(CLICK_EXECUTE_X, CLICK_EXECUTE_Y)

    inicio = time.time()
    gerou_csv = False

    while time.time() - inicio < timeout:
        if os.path.exists(simulated_file):
            if arquivo_estavel(simulated_file, segundos_estavel=8, intervalo=2):
                gerou_csv = True
                break

        time.sleep(3)

    try:
        processo.terminate()
        time.sleep(3)
        processo.kill()
    except Exception:
        pass

    matar_java()
    time.sleep(SLEEP_AFTER_KILL)

    if not gerou_csv:
        print(f"  Aviso: Hydro-BID não gerou/estabilizou o CSV em {timeout} s: {simulated_file}")

    return gerou_csv


def main():
    os.chdir(HYDROBID_DIR)

    if not os.path.exists(SETTINGS_FILE):
        print(f"Erro: não encontrei {SETTINGS_FILE}")
        return

    if not os.path.exists(HYDROBID_JAR):
        print(f"Erro: não encontrei {HYDROBID_JAR}")
        return

    backup_settings = f"settings_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    shutil.copy(SETTINGS_FILE, backup_settings)
    print(f"Backup do settings criado: {backup_settings}")

    preparar_settings(SETTINGS_FILE)

    resultados = []
    ranking_parcial = "ranking_parametros_hydrobid_FDC_v4_parcial.csv"

    print(f"\nIniciando calibração FDC com clique automático: {N_SIMULATIONS} simulações...")
    print("Não mexa no mouse/teclado enquanto o Hydro-BID estiver abrindo e executando.")
    print("Para parar: Ctrl + C no terminal.\n")

    for i in range(N_SIMULATIONS):
        params_atuais = {k: random.uniform(v[0], v[1]) for k, v in PARAM_RANGES.items()}

        print(f"[{i + 1}/{N_SIMULATIONS}] Testando:")
        print({k: round(v, 6) for k, v in params_atuais.items()})

        update_settings(SETTINGS_FILE, params_atuais)

        comando = f'java -jar "{HYDROBID_JAR}" -f "{SETTINGS_FILE}"'

        ok = rodar_hydrobid_com_clique(comando, SIMULATED_FILE, timeout=TIMEOUT_PER_RUN)
        if not ok:
            continue

        try:
            obs, sim = ler_saida_hydrobid(SIMULATED_FILE)
            metricas = calcular_score_final(obs, sim)

            res = params_atuais.copy()
            res.update(metricas)
            resultados.append(res)

            print(
                f"  Score={metricas['Score_Final']:.4f} | "
                f"FDC_RMSE={metricas['FDC_RMSE_Log']:.4f} | "
                f"NSE={metricas['NSE']:.3f} | "
                f"LogNSE={metricas['Log_NSE']:.3f} | "
                f"PBIAS={metricas['PBIAS_percent']:.1f}% | "
                f"Q90 sim/obs={metricas['Q90_sim']:.2f}/{metricas['Q90_obs']:.2f} | "
                f"Q95 sim/obs={metricas['Q95_sim']:.2f}/{metricas['Q95_obs']:.2f} | "
                f"Erro Q95={metricas['Erro_Q95_percent']:.1f}%"
            )

            pd.DataFrame(resultados).sort_values(by="Score_Final", ascending=False).to_csv(
                ranking_parcial, index=False, encoding="utf-8-sig"
            )

        except Exception as e:
            print(f"  Erro ao processar saída: {e}")

    if not resultados:
        print("\nNenhum resultado válido foi gerado.")
        return

    df_resultados = pd.DataFrame(resultados).sort_values(by="Score_Final", ascending=False)

    output_ranking = "ranking_parametros_hydrobid_FDC_v4.csv"
    df_resultados.to_csv(output_ranking, index=False, encoding="utf-8-sig")

    melhor = df_resultados.iloc[0]

    print("\n======================================================")
    print("CALIBRAÇÃO CONCLUÍDA")
    print(f"Arquivo final salvo: {output_ranking}")
    print(f"Arquivo parcial salvo: {ranking_parcial}")
    print("======================================================\n")

    print("MELHOR CONJUNTO DE PARÂMETROS:")
    for p in PARAM_RANGES.keys():
        print(f"{p}={melhor[p]:.6f}")

    print("\nMÉTRICAS DO MELHOR RESULTADO:")
    print(f"Score_Final = {melhor['Score_Final']:.4f}")
    print(f"FDC_RMSE_Log = {melhor['FDC_RMSE_Log']:.4f}")
    print(f"NSE = {melhor['NSE']:.3f}")
    print(f"Log_NSE = {melhor['Log_NSE']:.3f}")
    print(f"PBIAS = {melhor['PBIAS_percent']:.1f}%")
    print(f"Q90 observado = {melhor['Q90_obs']:.3f}")
    print(f"Q90 simulado = {melhor['Q90_sim']:.3f}")
    print(f"Q95 observado = {melhor['Q95_obs']:.3f}")
    print(f"Q95 simulado = {melhor['Q95_sim']:.3f}")
    print(f"Erro Q95 = {melhor['Erro_Q95_percent']:.1f}%")

    print("\nTOP 10:")
    cols_top = list(PARAM_RANGES.keys()) + [
        "Score_Final", "FDC_RMSE_Log", "NSE", "Log_NSE",
        "PBIAS_percent", "Q90_obs", "Q90_sim", "Q95_obs", "Q95_sim",
        "Erro_Q95_percent", "Erro_rel_Q40_Q95"
    ]
    print(df_resultados[cols_top].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
