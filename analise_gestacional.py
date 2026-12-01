"""Análise descritiva gestacional e gráficos para integração com a interface.

As funções recebem registros como DataFrame do Pandas ou iterável de dicionários.
Campos opcionais esperados: ``registrado_em``, ``semana_gestacional``,
``horas_sono``, ``sintomas``, ``humor``, ``disposicao`` e, para gráficos
populacionais, ``id_usuario``. O módulo não executa consultas nem faz
inferências ou diagnósticos clínicos.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.figure import Figure


_COLUNA_DATA = "registrado_em"
_COLUNA_SEMANA = "semana_gestacional"
_COLUNA_SONO = "horas_sono"
_COLUNA_SINTOMAS = "sintomas"
_COLUNA_HUMOR = "humor"
_COLUNA_DISPOSICAO = "disposicao"

_AVISO_CRITICO = (
    "Os sinais descritos podem exigir avaliação imediata. Procure atendimento "
    "médico de urgência agora ou ligue 192 (SAMU). Este aviso não é um "
    "diagnóstico."
)
_SINAIS_CRITICOS = (
    "sangramento vaginal",
    "sangramento",
    "dor intensa",
    "dor muito forte",
    "falta de ar",
    "dificuldade para respirar",
    "reducao dos movimentos fetais",
    "diminuicao dos movimentos fetais",
    "movimentos fetais reduzidos",
    "bebê parou de mexer",
    "bebe parou de mexer",
    "nao sinto o bebe mexer",
    "nao sinto o bebê mexer",
)


def _para_dataframe(registros: Any) -> pd.DataFrame:
    """Converte registros para DataFrame sem modificar o objeto recebido."""
    if registros is None:
        return pd.DataFrame()
    if isinstance(registros, pd.DataFrame):
        return registros.copy()
    return pd.DataFrame(list(registros))


def _normalizar_data(valor: Any) -> pd.Timestamp | None:
    if valor is None or pd.isna(valor):
        return None
    resultado = pd.to_datetime(valor, errors="coerce")
    if pd.isna(resultado):
        return None
    timestamp = pd.Timestamp(resultado)
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_localize(None)
    return timestamp


def filtrar_registros_por_periodo(
    registros: Any,
    data_inicio: date | datetime | str | None = None,
    data_fim: date | datetime | str | None = None,
    coluna_data: str = _COLUNA_DATA,
) -> pd.DataFrame:
    """Filtra registros pelo intervalo inclusivo; sem datas, retorna todos."""
    dados = _para_dataframe(registros)
    if data_inicio is None and data_fim is None:
        return dados.reset_index(drop=True)
    if coluna_data not in dados.columns:
        return dados.iloc[0:0].reset_index(drop=True)

    datas = pd.to_datetime(dados[coluna_data], errors="coerce")
    if getattr(datas.dt, "tz", None) is not None:
        datas = datas.dt.tz_localize(None)
    mascara = datas.notna()
    inicio = _normalizar_data(data_inicio)
    fim = _normalizar_data(data_fim)
    if inicio is not None:
        mascara &= datas >= inicio
    if fim is not None:
        # Inclui o dia final completo quando o limite é uma data sem horário.
        if fim == fim.normalize():
            fim += pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
        mascara &= datas <= fim
    return dados.loc[mascara].reset_index(drop=True)


def _adicionar_chave_semana(dados: pd.DataFrame) -> pd.DataFrame:
    """Usa semana gestacional ou, como alternativa, a semana-calendário."""
    resultado = dados.copy()
    if _COLUNA_SEMANA in resultado.columns:
        semana = pd.to_numeric(resultado[_COLUNA_SEMANA], errors="coerce")
    elif _COLUNA_DATA in resultado.columns:
        datas = pd.to_datetime(resultado[_COLUNA_DATA], errors="coerce")
        semana = datas.dt.to_period("W").dt.start_time
    else:
        semana = pd.Series(pd.NA, index=resultado.index)
    resultado["_semana_analise"] = semana
    return resultado


def _serie_media_semanal(dados: pd.DataFrame, coluna: str) -> pd.Series:
    if coluna not in dados.columns:
        return pd.Series(dtype="float64", name=coluna)
    valores = pd.to_numeric(dados[coluna], errors="coerce")
    trabalho = dados.assign(_valor=valores).dropna(
        subset=["_semana_analise", "_valor"]
    )
    if trabalho.empty:
        return pd.Series(dtype="float64", name=coluna)
    serie = trabalho.groupby("_semana_analise", sort=True)["_valor"].mean()
    serie.name = coluna
    return serie


def _resumo_semanal_categoria(dados: pd.DataFrame, coluna: str) -> pd.Series:
    if coluna not in dados.columns:
        return pd.Series(dtype="object", name=coluna)
    trabalho = dados.dropna(subset=["_semana_analise", coluna])
    if trabalho.empty:
        return pd.Series(dtype="object", name=coluna)

    numericos = pd.to_numeric(trabalho[coluna], errors="coerce")
    if numericos.notna().all():
        return trabalho.assign(_valor=numericos).groupby(
            "_semana_analise", sort=True
        )["_valor"].mean().rename(coluna)

    def moda(valores: pd.Series) -> str | None:
        frequentes = valores.astype(str).mode()
        return frequentes.iloc[0] if not frequentes.empty else None

    return trabalho.groupby("_semana_analise", sort=True)[coluna].agg(moda).rename(coluna)


def _separar_sintomas(valor: Any) -> list[str]:
    if valor is None or (not isinstance(valor, (list, tuple, set)) and pd.isna(valor)):
        return []
    itens = valor if isinstance(valor, (list, tuple, set)) else re.split(r"[,;|\n]+", str(valor))
    return [str(item).strip() for item in itens if str(item).strip()]


def _frequencia_sintomas(dados: pd.DataFrame) -> pd.Series:
    if _COLUNA_SINTOMAS not in dados.columns:
        return pd.Series(dtype="int64", name="frequencia")
    sintomas = [
        sintoma
        for valor in dados[_COLUNA_SINTOMAS]
        for sintoma in _separar_sintomas(valor)
    ]
    if not sintomas:
        return pd.Series(dtype="int64", name="frequencia")
    return pd.Series(sintomas, dtype="string").value_counts().rename("frequencia")


def calcular_metricas_gestante(
    registros: Any,
    data_inicio: date | datetime | str | None = None,
    data_fim: date | datetime | str | None = None,
) -> dict[str, Any]:
    """Calcula médias semanais de sono, sintomas e evolução descritiva.

    Para a média semanal, usa ``semana_gestacional`` quando disponível; caso
    contrário, agrupa pela semana-calendário derivada de ``registrado_em``.
    Humor/disposição numéricos são resumidos pela média e categorias pela moda.
    """
    filtrados = filtrar_registros_por_periodo(registros, data_inicio, data_fim)
    dados = _adicionar_chave_semana(filtrados)
    sono = _serie_media_semanal(dados, _COLUNA_SONO)
    sintomas = _frequencia_sintomas(filtrados)
    humor = _resumo_semanal_categoria(dados, _COLUNA_HUMOR)
    disposicao = _resumo_semanal_categoria(dados, _COLUNA_DISPOSICAO)
    evolucao = pd.concat(
        (humor.rename("humor"), disposicao.rename("disposicao")),
        axis=1,
    ).sort_index()
    evolucao.index.name = "semana"
    return {
        "media_semanal_sono": sono,
        "frequencia_sintomas": sintomas,
        "evolucao_humor_disposicao": evolucao,
        "registros_analisados": filtrados,
    }


def gerar_insights_textuais(
    metricas: dict[str, Any],
    consultas: Any = None,
    hoje: date | datetime | None = None,
    limite_sono_horas: float = 7.0,
    limite_baixa_disposicao: float = 2.0,
    minimo_repeticoes_sintoma: int = 3,
) -> list[str]:
    """Gera lembretes educativos por regras, sem diagnóstico ou causalidade."""
    insights: list[str] = []
    sono = metricas.get("media_semanal_sono", pd.Series(dtype="float64"))
    evolucao = metricas.get("evolucao_humor_disposicao", pd.DataFrame())
    sintomas = metricas.get("frequencia_sintomas", pd.Series(dtype="int64"))

    if isinstance(sono, pd.Series) and not sono.empty:
        ultimas = sono.dropna().tail(2)
        if not ultimas.empty and float(ultimas.iloc[-1]) < limite_sono_horas:
            insights.append(
                "A média recente de sono ficou abaixo de "
                f"{limite_sono_horas:g} horas. Se isso preocupa você, converse "
                "com sua equipe de pré-natal."
            )
        if len(ultimas) == 2 and float(ultimas.iloc[-1]) < float(ultimas.iloc[0]):
            mensagem = "A média de sono diminuiu entre as semanas analisadas."
            if (
                isinstance(evolucao, pd.DataFrame)
                and "disposicao" in evolucao.columns
                and len(evolucao) >= 2
            ):
                disposicao = pd.to_numeric(evolucao["disposicao"], errors="coerce").dropna().tail(2)
                if len(disposicao) == 2 and disposicao.iloc[-1] < limite_baixa_disposicao:
                    mensagem += (
                        " Também há um registro recente de disposição mais baixa; "
                        "isso é apenas uma associação temporal, não indica causa."
                    )
            insights.append(mensagem + " Observe como se sente e, se necessário, converse com sua equipe.")

    if isinstance(sintomas, pd.Series) and not sintomas.empty:
        recorrentes = sintomas[sintomas >= minimo_repeticoes_sintoma].sort_values(ascending=False)
        if not recorrentes.empty:
            nomes = ", ".join(str(nome) for nome in recorrentes.index[:3])
            insights.append(
                f"Você registrou repetidamente: {nomes}. Se persistirem ou "
                "causarem preocupação, compartilhe esses registros com sua equipe de pré-natal."
            )

    data_atual = hoje.date() if isinstance(hoje, datetime) else (hoje or date.today())
    if consultas is not None:
        proximas = []
        for consulta in _para_dataframe(consultas).to_dict("records"):
            valor = consulta.get("data_consulta", consulta.get("data"))
            data_consulta = _normalizar_data(valor)
            if data_consulta is not None and data_atual <= data_consulta.date() <= data_atual + timedelta(days=7):
                proximas.append(data_consulta.date())
        if proximas:
            data_proxima = min(proximas)
            insights.append(
                "Lembrete: há uma consulta próxima em "
                f"{data_proxima.strftime('%d/%m/%Y')}. Confira o horário e o local com sua equipe."
            )

    if not insights:
        insights.append(
            "Continue registrando suas observações. Esses resumos são informativos "
            "e não substituem a avaliação da sua equipe de saúde."
        )
    return insights


def verificar_alerta_critico(texto_ou_sintomas: Any) -> str | None:
    """Retorna orientação urgente se o texto citar sinal de gravidade conhecido."""
    if texto_ou_sintomas is None:
        return None
    if isinstance(texto_ou_sintomas, (list, tuple, set)):
        texto = " ".join(str(item) for item in texto_ou_sintomas)
    else:
        texto = str(texto_ou_sintomas)
    normalizado = unicodedata.normalize("NFKD", texto.casefold())
    normalizado = "".join(char for char in normalizado if not unicodedata.combining(char))
    normalizado = re.sub(r"\s+", " ", normalizado)
    if any(sinal in normalizado for sinal in _SINAIS_CRITICOS):
        return _AVISO_CRITICO
    return None


def grafico_evolucao_semanal_sono(registros: Any) -> Figure:
    """Cria uma Figure de linha com a média semanal de horas de sono."""
    metricas = calcular_metricas_gestante(registros)
    sono = metricas["media_semanal_sono"]
    figura, eixo = plt.subplots(figsize=(8, 4), constrained_layout=True)
    if sono.empty:
        eixo.text(0.5, 0.5, "Sem registros de sono", ha="center", va="center", transform=eixo.transAxes)
    else:
        eixo.plot(sono.index.astype(str), sono.values, marker="o", color="#d7658a")
        eixo.set_xlabel("Semana gestacional ou semana-calendário")
        eixo.set_ylabel("Média de horas")
        eixo.grid(True, alpha=0.25)
    eixo.set_title("Evolução semanal do sono")
    return figura


def grafico_sintomas_mais_frequentes(registros: Any, limite: int = 8) -> Figure:
    """Cria uma Figure de barras com os sintomas mais registrados."""
    if isinstance(limite, bool) or not isinstance(limite, int) or limite < 1:
        raise ValueError("limite deve ser um inteiro positivo.")
    sintomas = calcular_metricas_gestante(registros)["frequencia_sintomas"].head(limite)
    figura, eixo = plt.subplots(figsize=(8, 4), constrained_layout=True)
    if sintomas.empty:
        eixo.text(0.5, 0.5, "Sem sintomas registrados", ha="center", va="center", transform=eixo.transAxes)
    else:
        sintomas.sort_values().plot.barh(ax=eixo, color="#8aa6c1")
        eixo.set_xlabel("Frequência dos registros")
        eixo.set_ylabel("")
    eixo.set_title("Sintomas mais registrados")
    return figura


def _trimestre_da_linha(linha: pd.Series) -> str | None:
    valor = linha.get("trimestre")
    if valor is not None and not pd.isna(valor):
        texto = str(valor).strip().casefold()
        correspondencia = re.search(r"[123]", texto)
        if correspondencia:
            return f"{correspondencia.group(0)}º trimestre"
    semana = pd.to_numeric(linha.get(_COLUNA_SEMANA), errors="coerce")
    if pd.isna(semana) or not 1 <= semana <= 42:
        return None
    return "1º trimestre" if semana <= 13 else "2º trimestre" if semana <= 27 else "3º trimestre"


def grafico_distribuicao_por_trimestre(gestantes: Any) -> Figure:
    """Cria uma Figure de rosca com gestantes por trimestre.

    Se houver várias linhas por gestante identificada, usa o registro mais
    recente por ``registrado_em``; sem identificador, cada linha representa
    uma gestante.
    """
    dados = _para_dataframe(gestantes)
    if "id_usuario" in dados.columns:
        if _COLUNA_DATA in dados.columns:
            dados[_COLUNA_DATA] = pd.to_datetime(dados[_COLUNA_DATA], errors="coerce")
            dados = datos_ordenados = dados.sort_values(_COLUNA_DATA, na_position="first")
            dados = datos_ordenados.drop_duplicates("id_usuario", keep="last")
        else:
            dados = dados.drop_duplicates("id_usuario", keep="last")
    trimestres = [
        trimestre
        for _, linha in dados.iterrows()
        if (trimestre := _trimestre_da_linha(linha)) is not None
    ]
    contagens = pd.Series(trimestres, dtype="string").value_counts().reindex(
        ["1º trimestre", "2º trimestre", "3º trimestre"], fill_value=0
    )
    figura, eixo = plt.subplots(figsize=(6, 5), constrained_layout=True)
    valores = contagens[contagens > 0]
    if valores.empty:
        eixo.text(0.5, 0.5, "Sem dados de trimestre", ha="center", va="center", transform=eixo.transAxes)
    else:
        eixo.pie(
            valores.values,
            labels=valores.index,
            autopct="%1.0f%%",
            startangle=90,
            wedgeprops={"width": 0.42, "edgecolor": "white"},
        )
        eixo.axis("equal")
    eixo.set_title("Gestantes por trimestre")
    return figura


# Alias de nome curto para consumidores existentes ou futuros.
grafico_gestantes_por_trimestre = grafico_distribuicao_por_trimestre
