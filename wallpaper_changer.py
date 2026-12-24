"""Ajustador de Wallpaper HD — efeitos avançados + multi-monitor + luzes + auto-update.
Windows only. Requer: Pillow
"""
from __future__ import annotations

import contextlib
import ctypes
from ctypes import wintypes
import glob
import io
import json
import math
import os
import random
import subprocess
import sys
import threading
import tkinter as tk
import urllib.request
import wave
from tkinter import colorchooser, filedialog, messagebox, ttk
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

MIN_RES = 100
MAX_RES = 16384
SLIDER_MIN = 0.5
SLIDER_MAX = 1.5
REALTIME_DEBOUNCE_MS = 180
PREVIEW_W = 400
PREVIEW_H = 224
MAX_GLOWS = 12

APP_VERSION = "1.0.0"
GITHUB_REPO = "SEU_USUARIO/SEU_REPO"  # Ex.: "Gleyson/ajustador-wallpaper-hd"
RELEASE_ASSET_NAME = "wallpaper_changer.exe"

SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02


def _caminho_recurso(nome: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nome)


def _pasta_config() -> str:
    appdata = os.getenv("APPDATA")
    if appdata:
        pasta = os.path.join(appdata, "AjustadorWallpaperHD")
    else:
        pasta = os.path.join(os.path.expanduser("~"), ".ajustador_wallpaper_hd")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _parse_versao(v: str) -> tuple[int, ...]:
    limpo = (v or "").strip().lstrip("vV")
    partes = []
    for pedaco in limpo.split("."):
        num = "".join(ch for ch in pedaco if ch.isdigit())
        partes.append(int(num) if num else 0)
    return tuple(partes) if partes else (0,)


def buscar_release_github(repo: str = GITHUB_REPO, asset_name: str = RELEASE_ASSET_NAME) -> dict | None:
    if not repo or "SEU_USUARIO/" in repo:
        return None
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "AjustadorWallpaperHD-Updater",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        dados = json.loads(resp.read().decode("utf-8"))

    tag = str(dados.get("tag_name") or "").strip()
    assets = dados.get("assets") or []
    download_url = None
    for asset in assets:
        if str(asset.get("name") or "").lower() == asset_name.lower():
            download_url = asset.get("browser_download_url")
            break

    if not tag or not download_url:
        return None
    return {"version": tag, "url": download_url}


def aplicar_atualizacao_exe(download_url: str, on_progress=None) -> None:
    if not getattr(sys, "frozen", False):
        raise RuntimeError("Auto-update funciona apenas no executável compilado (.exe).")

    exe_atual = os.path.abspath(sys.executable)
    pasta_temp = os.getenv("TEMP") or os.getcwd()
    exe_novo = os.path.join(pasta_temp, "wallpaper_changer_update.exe")
    bat_update = os.path.join(pasta_temp, "aplicar_update_wallpaper.bat")

    req = urllib.request.Request(download_url, headers={"User-Agent": "AjustadorWallpaperHD-Updater"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        baixado = 0
        with open(exe_novo, "wb") as f:
            while True:
                bloco = resp.read(65536)
                if not bloco:
                    break
                f.write(bloco)
                baixado += len(bloco)
                if on_progress and total > 0:
                    on_progress(min(95, int(baixado * 95 / total)))

    pid = os.getpid()
    conteudo_bat = f"""@echo off
setlocal
set "PID={pid}"
set "TARGET={exe_atual}"
set "NEWEXE={exe_novo}"

:waitloop
tasklist /FI "PID eq %PID%" 2>NUL | find /I "%PID%" >NUL
if not errorlevel 1 (
    timeout /t 1 /nobreak >NUL
    goto waitloop
)

copy /Y "%NEWEXE%" "%TARGET%" >NUL
if errorlevel 1 (
    timeout /t 2 /nobreak >NUL
    copy /Y "%NEWEXE%" "%TARGET%" >NUL
)

start "" "%TARGET%"
del /F /Q "%NEWEXE%" >NUL 2>&1
del /F /Q "%~f0" >NUL 2>&1
"""
    with open(bat_update, "w", encoding="utf-8") as f:
        f.write(conteudo_bat)

    if on_progress:
        on_progress(100)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_update],
        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
        close_fds=True,
    )


TRANSLATIONS = {
    "pt_BR": {
        "app_title": "Ajustador de Wallpaper HD",
        "tab_base": "Base",
        "tab_efeitos": "Efeitos",
        "tab_luzes": "Luzes",
        "tab_monitores": "Monitores",
        "card_resolucao": "Resolução alvo",
        "card_ajustes": "Ajustes básicos",
        "card_enquadramento": "Enquadramento",
        "card_idioma": "Idioma",
        "fonte_atual": "Fonte: Wallpaper atual do Windows",
        "arquivo_prefixo": "Arquivo: {nome}",
        "btn_escolher": "Escolher imagem",
        "btn_usar_atual": "Usar atual",
        "lbl_largura": "Largura",
        "lbl_altura": "Altura",
        "btn_detectar": "Detectar",
        "lbl_brilho": "Brilho",
        "lbl_contraste": "Contraste",
        "lbl_saturacao": "Saturação",
        "btn_resetar_todos": "Resetar básicos",
        "modo_recortar": "Recortar e preencher",
        "modo_encaixar": "Encaixar (bordas pretas)",
        "modo_esticar": "Esticar",
        "chk_nitidez": "Nitidez ao aumentar resolução",
        "btn_aplicar": "Aplicar wallpaper",
        "btn_aplicando": "Aplicando…",
        "btn_exportar": "Exportar imagem…",
        "btn_update": "Update",
        "btn_cancelar": "Cancelar",
        "preview_sem": "Sem prévia",
        "preview_erro": "Erro na prévia",
        "status_pronto": "Pronto",
        "status_aplicando": "Processando…",
        "status_ok": "Wallpaper aplicado",
        "status_erro": "Falha ao aplicar",
        "status_export_ok": "Imagem exportada",
        "dlg_titulo_imagem": "Selecione a imagem",
        "dlg_tipos_imagem": "Imagens",
        "dlg_salvar": "Salvar imagem processada",
        "err_dimensoes": "Largura/altura entre {min} e {max}.",
        "err_origem": "Imagem de origem não encontrada.",
        "err_processar": "Falha:\n{erro}",
        "err_inesperado": "Erro",
        "err_titulo": "Erro",
        "lang_pt": "Português (Brasil)",
        "lang_en": "English",
        "lang_es": "Español",
        "lang_ru": "Русский",
        "fx_temp": "Temperatura de cor",
        "fx_vinheta": "Vinheta",
        "fx_grain": "Granulação",
        "fx_chroma": "Aberração cromática",
        "fx_blur_borda": "Desfoque nas bordas",
        "fx_hdr": "HDR (sombras/altas)",
        "fx_sombra": "Sombras",
        "fx_meios": "Meios-tons",
        "fx_altas": "Altas luzes",
        "fx_sepias": "Filtro de cor",
        "fx_none": "Nenhum",
        "fx_sepia": "Sépia",
        "fx_bw": "Preto e branco",
        "fx_rotacao": "Rotação",
        "fx_rot0": "0°",
        "fx_rot90": "90°",
        "fx_rot180": "180°",
        "fx_rot270": "270°",
        "fx_espelhar_h": "Espelhar horizontal",
        "fx_espelhar_v": "Espelhar vertical",
        "fx_marca": "Marca d'água / texto",
        "fx_marca_txt": "Texto",
        "fx_marca_op": "Opacidade texto",
        "fx_reset": "Resetar efeitos",
        "fx_textura": "Textura (ruído fino)",
        "luz_titulo": "Luzes coloridas na imagem",
        "luz_ajuda": "Clique na prévia para adicionar uma luz. Arraste para mover. Duplo clique remove.",
        "luz_cor": "Cor da próxima luz",
        "luz_raio": "Raio",
        "luz_intensidade": "Intensidade",
        "luz_limpar": "Limpar todas",
        "luz_add": "Adicionar no centro",
        "luz_max": "Máximo de luzes atingido",
        "mon_titulo": "Monitores detectados",
        "mon_modo": "Modo de aplicação",
        "mon_primary": "Só monitor principal",
        "mon_all": "Todos iguais",
        "mon_span": "Estender em todos (uma imagem)",
        "mon_per": "Diferente por monitor",
        "mon_refresh": "Atualizar lista",
        "mon_aplicar_sel": "Aplicar no selecionado",
        "mon_principal": "Principal",
        "mon_mudanca": "Monitores alterados. Deseja reaplicar o wallpaper?",
        "btn_comparar": "Antes (segurar)",
        "progress": "Processando {pct}%",
    },
    "en": {
        "app_title": "HD Wallpaper Adjuster",
        "tab_base": "Base",
        "tab_efeitos": "Effects",
        "tab_luzes": "Lights",
        "tab_monitores": "Monitors",
        "card_resolucao": "Target resolution",
        "card_ajustes": "Basic adjustments",
        "card_enquadramento": "Framing",
        "card_idioma": "Language",
        "fonte_atual": "Source: Current Windows wallpaper",
        "arquivo_prefixo": "File: {nome}",
        "btn_escolher": "Choose image",
        "btn_usar_atual": "Use current",
        "lbl_largura": "Width",
        "lbl_altura": "Height",
        "btn_detectar": "Detect",
        "lbl_brilho": "Brightness",
        "lbl_contraste": "Contrast",
        "lbl_saturacao": "Saturation",
        "btn_resetar_todos": "Reset basics",
        "modo_recortar": "Crop and fill",
        "modo_encaixar": "Fit (black bars)",
        "modo_esticar": "Stretch",
        "chk_nitidez": "Sharpen when upscaling",
        "btn_aplicar": "Apply wallpaper",
        "btn_aplicando": "Applying…",
        "btn_exportar": "Export image…",
        "btn_update": "Update",
        "btn_cancelar": "Cancel",
        "preview_sem": "No preview",
        "preview_erro": "Preview error",
        "status_pronto": "Ready",
        "status_aplicando": "Processing…",
        "status_ok": "Wallpaper applied",
        "status_erro": "Failed to apply",
        "status_export_ok": "Image exported",
        "dlg_titulo_imagem": "Select image",
        "dlg_tipos_imagem": "Images",
        "dlg_salvar": "Save processed image",
        "err_dimensoes": "Width/height between {min} and {max}.",
        "err_origem": "Source image not found.",
        "err_processar": "Failed:\n{erro}",
        "err_inesperado": "Error",
        "err_titulo": "Error",
        "lang_pt": "Português (Brasil)",
        "lang_en": "English",
        "lang_es": "Español",
        "lang_ru": "Русский",
        "fx_temp": "Color temperature",
        "fx_vinheta": "Vignette",
        "fx_grain": "Film grain",
        "fx_chroma": "Chromatic aberration",
        "fx_blur_borda": "Edge blur",
        "fx_hdr": "HDR (shadows/highlights)",
        "fx_sombra": "Shadows",
        "fx_meios": "Midtones",
        "fx_altas": "Highlights",
        "fx_sepias": "Color filter",
        "fx_none": "None",
        "fx_sepia": "Sepia",
        "fx_bw": "Black & white",
        "fx_rotacao": "Rotation",
        "fx_rot0": "0°",
        "fx_rot90": "90°",
        "fx_rot180": "180°",
        "fx_rot270": "270°",
        "fx_espelhar_h": "Flip horizontal",
        "fx_espelhar_v": "Flip vertical",
        "fx_marca": "Watermark / text",
        "fx_marca_txt": "Text",
        "fx_marca_op": "Text opacity",
        "fx_reset": "Reset effects",
        "fx_textura": "Fine texture noise",
        "luz_titulo": "Colored lights on image",
        "luz_ajuda": "Click preview to add a light. Drag to move. Double-click to remove.",
        "luz_cor": "Next light color",
        "luz_raio": "Radius",
        "luz_intensidade": "Intensity",
        "luz_limpar": "Clear all",
        "luz_add": "Add at center",
        "luz_max": "Maximum lights reached",
        "mon_titulo": "Detected monitors",
        "mon_modo": "Apply mode",
        "mon_primary": "Primary monitor only",
        "mon_all": "All identical",
        "mon_span": "Span across all",
        "mon_per": "Different per monitor",
        "mon_refresh": "Refresh list",
        "mon_aplicar_sel": "Apply to selected",
        "mon_principal": "Primary",
        "mon_mudanca": "Monitors changed. Reapply wallpaper?",
        "btn_comparar": "Before (hold)",
        "progress": "Processing {pct}%",
    },
    "es": {
        "app_title": "Ajustador de Wallpaper HD",
        "tab_base": "Base",
        "tab_efeitos": "Efectos",
        "tab_luzes": "Luces",
        "tab_monitores": "Monitores",
        "card_resolucao": "Resolución objetivo",
        "card_ajustes": "Ajustes básicos",
        "card_enquadramento": "Encuadre",
        "card_idioma": "Idioma",
        "fonte_atual": "Fuente: Wallpaper actual de Windows",
        "arquivo_prefixo": "Archivo: {nome}",
        "btn_escolher": "Elegir imagen",
        "btn_usar_atual": "Usar actual",
        "lbl_largura": "Ancho",
        "lbl_altura": "Alto",
        "btn_detectar": "Detectar",
        "lbl_brilho": "Brillo",
        "lbl_contraste": "Contraste",
        "lbl_saturacao": "Saturación",
        "btn_resetar_todos": "Restablecer básicos",
        "modo_recortar": "Recortar y rellenar",
        "modo_encaixar": "Ajustar (bordes negros)",
        "modo_esticar": "Estirar",
        "chk_nitidez": "Nitidez al aumentar resolución",
        "btn_aplicar": "Aplicar wallpaper",
        "btn_aplicando": "Aplicando…",
        "btn_exportar": "Exportar imagen…",
        "btn_update": "Update",
        "btn_cancelar": "Cancelar",
        "preview_sem": "Sin vista previa",
        "preview_erro": "Error en vista previa",
        "status_pronto": "Listo",
        "status_aplicando": "Procesando…",
        "status_ok": "Wallpaper aplicado",
        "status_erro": "Error al aplicar",
        "status_export_ok": "Imagen exportada",
        "dlg_titulo_imagem": "Seleccione la imagen",
        "dlg_tipos_imagem": "Imágenes",
        "dlg_salvar": "Guardar imagen procesada",
        "err_dimensoes": "Ancho/alto entre {min} y {max}.",
        "err_origem": "No se encontró la imagen de origen.",
        "err_processar": "Error:\n{erro}",
        "err_inesperado": "Error",
        "err_titulo": "Error",
        "lang_pt": "Português (Brasil)",
        "lang_en": "English",
        "lang_es": "Español",
        "lang_ru": "Русский",
        "fx_temp": "Temperatura de color",
        "fx_vinheta": "Viñeta",
        "fx_grain": "Granulado",
        "fx_chroma": "Aberración cromática",
        "fx_blur_borda": "Desenfoque en bordes",
        "fx_hdr": "HDR (sombras/altas)",
        "fx_sombra": "Sombras",
        "fx_meios": "Medios tonos",
        "fx_altas": "Altas luces",
        "fx_sepias": "Filtro de color",
        "fx_none": "Ninguno",
        "fx_sepia": "Sepia",
        "fx_bw": "Blanco y negro",
        "fx_rotacao": "Rotación",
        "fx_rot0": "0°",
        "fx_rot90": "90°",
        "fx_rot180": "180°",
        "fx_rot270": "270°",
        "fx_espelhar_h": "Espejo horizontal",
        "fx_espelhar_v": "Espejo vertical",
        "fx_marca": "Marca de agua / texto",
        "fx_marca_txt": "Texto",
        "fx_marca_op": "Opacidad del texto",
        "fx_reset": "Restablecer efectos",
        "fx_textura": "Textura (ruido fino)",
        "luz_titulo": "Luces de color en la imagen",
        "luz_ajuda": "Clic en la vista previa para añadir. Arrastre para mover. Doble clic elimina.",
        "luz_cor": "Color de la próxima luz",
        "luz_raio": "Radio",
        "luz_intensidade": "Intensidad",
        "luz_limpar": "Borrar todas",
        "luz_add": "Añadir al centro",
        "luz_max": "Máximo de luces alcanzado",
        "mon_titulo": "Monitores detectados",
        "mon_modo": "Modo de aplicación",
        "mon_primary": "Solo monitor principal",
        "mon_all": "Todos iguales",
        "mon_span": "Extender en todos",
        "mon_per": "Diferente por monitor",
        "mon_refresh": "Actualizar lista",
        "mon_aplicar_sel": "Aplicar al seleccionado",
        "mon_principal": "Principal",
        "mon_mudanca": "Monitores cambiados. ¿Reaplicar wallpaper?",
        "btn_comparar": "Antes (mantener)",
        "progress": "Procesando {pct}%",
    },
    "ru": {
        "app_title": "HD Редактор обоев",
        "tab_base": "База",
        "tab_efeitos": "Эффекты",
        "tab_luzes": "Огни",
        "tab_monitores": "Мониторы",
        "card_resolucao": "Целевое разрешение",
        "card_ajustes": "Базовые настройки",
        "card_enquadramento": "Кадрирование",
        "card_idioma": "Язык",
        "fonte_atual": "Источник: текущие обои Windows",
        "arquivo_prefixo": "Файл: {nome}",
        "btn_escolher": "Выбрать изображение",
        "btn_usar_atual": "Текущие обои",
        "lbl_largura": "Ширина",
        "lbl_altura": "Высота",
        "btn_detectar": "Определить",
        "lbl_brilho": "Яркость",
        "lbl_contraste": "Контраст",
        "lbl_saturacao": "Насыщенность",
        "btn_resetar_todos": "Сбросить базовые",
        "modo_recortar": "Обрезать и заполнить",
        "modo_encaixar": "Вписать (чёрные поля)",
        "modo_esticar": "Растянуть",
        "chk_nitidez": "Резкость при увеличении",
        "btn_aplicar": "Применить обои",
        "btn_aplicando": "Применение…",
        "btn_exportar": "Экспорт изображения…",
        "btn_update": "Update",
        "btn_cancelar": "Отмена",
        "preview_sem": "Нет предпросмотра",
        "preview_erro": "Ошибка предпросмотра",
        "status_pronto": "Готово",
        "status_aplicando": "Обработка…",
        "status_ok": "Обои применены",
        "status_erro": "Ошибка применения",
        "status_export_ok": "Изображение сохранено",
        "dlg_titulo_imagem": "Выберите изображение",
        "dlg_tipos_imagem": "Изображения",
        "dlg_salvar": "Сохранить обработанное",
        "err_dimensoes": "Ширина/высота от {min} до {max}.",
        "err_origem": "Исходное изображение не найдено.",
        "err_processar": "Ошибка:\n{erro}",
        "err_inesperado": "Ошибка",
        "err_titulo": "Ошибка",
        "lang_pt": "Português (Brasil)",
        "lang_en": "English",
        "lang_es": "Español",
        "lang_ru": "Русский",
        "fx_temp": "Цветовая температура",
        "fx_vinheta": "Виньетка",
        "fx_grain": "Зернистость",
        "fx_chroma": "Хроматическая аберрация",
        "fx_blur_borda": "Размытие краёв",
        "fx_hdr": "HDR (тени/света)",
        "fx_sombra": "Тени",
        "fx_meios": "Средние тона",
        "fx_altas": "Света",
        "fx_sepias": "Цветовой фильтр",
        "fx_none": "Нет",
        "fx_sepia": "Сепия",
        "fx_bw": "Чёрно-белый",
        "fx_rotacao": "Поворот",
        "fx_rot0": "0°",
        "fx_rot90": "90°",
        "fx_rot180": "180°",
        "fx_rot270": "270°",
        "fx_espelhar_h": "Отразить по горизонтали",
        "fx_espelhar_v": "Отразить по вертикали",
        "fx_marca": "Водяной знак / текст",
        "fx_marca_txt": "Текст",
        "fx_marca_op": "Прозрачность текста",
        "fx_reset": "Сбросить эффекты",
        "fx_textura": "Текстура (мелкий шум)",
        "luz_titulo": "Цветные огни на изображении",
        "luz_ajuda": "Клик по предпросмотру — добавить. Перетащите. Двойной клик — удалить.",
        "luz_cor": "Цвет следующего огня",
        "luz_raio": "Радиус",
        "luz_intensidade": "Интенсивность",
        "luz_limpar": "Очистить все",
        "luz_add": "Добавить в центр",
        "luz_max": "Достигнут максимум огней",
        "mon_titulo": "Обнаруженные мониторы",
        "mon_modo": "Режим применения",
        "mon_primary": "Только основной",
        "mon_all": "Все одинаковые",
        "mon_span": "На все экраны (одно изображение)",
        "mon_per": "Разное на каждый",
        "mon_refresh": "Обновить список",
        "mon_aplicar_sel": "Применить к выбранному",
        "mon_principal": "Основной",
        "mon_mudanca": "Мониторы изменились. Переприменить обои?",
        "btn_comparar": "До (удерживать)",
        "progress": "Обработка {pct}%",
    },
}

NOVOS = {'banner': ('♥  Bar Pandemonium  🍸  ♥', '♥  Pandemonium Bar  🍸  ♥', '♥  Bar Pandemonium  🍸  ♥', '♥  Бар «Пандемониум»  🍸  ♥'), 'tab_magica': ('✨ Mágica', '✨ Magic', '✨ Magia', '✨ Магия'), 'surpresa': ('🎲 Me surpreenda!', '🎲 Surprise me!', '🎲 ¡Sorpréndeme!', '🎲 Удиви меня!'), 'desfazer': ('↩ Cancelar surpresa', '↩ Cancel surprise', '↩ Cancelar sorpresa', '↩ Отменить сюрприз'), 'sons': ('🔊 Sons', '🔊 Sounds', '🔊 Sonidos', '🔊 Звуки'), 'pre_0': ('🎬 Cinema', '🎬 Cinema', '🎬 Cine', '🎬 Кино'), 'pre_1': ('🌆 Vaporwave', '🌆 Vaporwave', '🌆 Vaporwave', '🌆 Vaporwave'), 'pre_2': ('👾 Retrô 8-bit', '👾 Retro 8-bit', '👾 Retro 8-bit', '👾 Ретро 8-бит'), 'pre_3': ('💀 Glitch', '💀 Glitch', '💀 Glitch', '💀 Глитч'), 'pre_4': ('💥 HQ', '💥 Comic', '💥 Cómic', '💥 Комикс'), 'pre_5': ('⚡ Neon', '⚡ Neon', '⚡ Neón', '⚡ Неон'), 'pre_6': ('📼 Foto antiga', '📼 Old photo', '📼 Foto antigua', '📼 Старое фото'), 'pre_7': ('🖤 Noir', '🖤 Noir', '🖤 Noir', '🖤 Нуар'), 'est_0': ('Nenhum', 'None', 'Ninguno', 'Нет'), 'est_1': ('Pixel art', 'Pixel art', 'Pixel art', 'Пиксель-арт'), 'est_2': ('Vaporwave', 'Vaporwave', 'Vaporwave', 'Vaporwave'), 'est_3': ('Glitch', 'Glitch', 'Glitch', 'Глитч'), 'est_4': ('Pôster / HQ', 'Poster / Comic', 'Póster / Cómic', 'Постер / Комикс'), 'est_5': ('Neon', 'Neon', 'Neón', 'Неон'), 'up_repo': ('Configure GITHUB_REPO antes de buscar atualizações.', 'Set GITHUB_REPO before checking for updates.', 'Configura GITHUB_REPO antes de buscar actualizaciones.', 'Укажите GITHUB_REPO перед проверкой обновлений.'), 'up_atual': ('Você já está na versão mais recente ({v}).', 'You are already on the latest version ({v}).', 'Ya tienes la versión más reciente ({v}).', 'У вас последняя версия ({v}).'), 'up_nova': ('Nova versão: {n} (atual: {v}).\nBaixar e reiniciar?', 'New version: {n} (current: {v}).\nDownload and restart?', 'Nueva versión: {n} (actual: {v}).\n¿Descargar y reiniciar?', 'Новая версия: {n} (текущая: {v}).\nСкачать и перезапустить?'), 'up_falha': ('Não foi possível verificar atualizações:\n{e}', 'Could not check for updates:\n{e}', 'No se pudo buscar actualizaciones:\n{e}', 'Не удалось проверить обновления:\n{e}'), 'up_baixando': ('Baixando atualização…', 'Downloading update…', 'Descargando actualización…', 'Загрузка обновления…')}
for _i, _l in enumerate(("pt_BR", "en", "es", "ru")):
    TRANSLATIONS[_l].update({k: v[_i] for k, v in NOVOS.items()})


# (frequência Hz, duração s) de cada som, gerado na hora: não precisa de arquivos externos
SONS = {"click": ((1400, .03),), "magia": ((660, .07), (880, .07), (1320, .14)),
        "volta": ((880, .07), (520, .12)), "ok": ((784, .09), (1175, .18)), "erro": ((220, .25),)}


def _criar_wav(caminho, notas, taxa=22050):
    dados = bytearray()
    for freq, dur in notas:
        n = int(taxa * dur)
        for i in range(n):
            vol = 7000 * (1 - i / n)
            dados += int(vol * math.sin(2 * math.pi * freq * i / taxa)).to_bytes(2, "little", signed=True)
    with wave.open(caminho, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(taxa)
        f.writeframes(bytes(dados))


GALERIA_BASE = "https://media.base44.com/images/public/6b2ccabc4c03a6a065caa4be/"
GALERIA = (  # (nome, categoria, arquivo)
    ("Sunset Grid", "Neon", "b83f9bc6a132b8ae154ac290c7b293e4"),
    ("Neon Rain", "Neon", "dc2b915382971ed8d677f56e285c537b"),
    ("Night Ridge", "Natureza", "0466dce0c049f06d1bdc68ec8f23b735"),
    ("Liquid Chrome", "Abstrato", "62d9046bf421407513b2c815908fd0ca"),
    ("Nebula", "Espaço", "1415530faa22f7074ec019fcb31037e1"),
    ("Crystal Peaks", "Natureza", "c4f8e3278a982023c7bcb357d59a1204"),
)
ATALHOS_RES = (("HD", 1280, 720), ("FHD", 1920, 1080), ("QHD", 2560, 1440),
               ("4K", 3840, 2160), ("Ultra", 3440, 1440), ("📱", 1080, 1920))


def baixar_galeria(codigo):
    """Baixa uma vez e reaproveita o arquivo salvo."""
    destino = os.path.join(_pasta_config(), codigo + ".png")
    if not os.path.isfile(destino):
        req = urllib.request.Request(GALERIA_BASE + codigo + "_generated_image.png",
                                     headers={"User-Agent": "AjustadorWallpaperHD"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            dados = resp.read()
        parcial = f"{destino}.{threading.get_ident()}.tmp"
        with open(parcial, "wb") as f:
            f.write(dados)
        os.replace(parcial, destino)
    return destino


NOVOS.update({'tab_galeria': ('🖼 Galeria', '🖼 Gallery', '🖼 Galería', '🖼 Галерея'), 'gal_favoritar': ('♥ Favoritar imagem atual', '♥ Favorite current image', '♥ Añadir imagen actual', '♥ В избранное'), 'gal_remover': ('Remover favorito', 'Remove favorite', 'Quitar favorito', 'Убрать из избранного'), 'gal_slide': ('🔁 Trocar favoritos a cada 10 min', '🔁 Rotate favorites every 10 min', '🔁 Cambiar favoritos cada 10 min', '🔁 Менять избранное каждые 10 мин'), 'gal_baixando': ('Baixando imagem…', 'Downloading image…', 'Descargando imagen…', 'Загрузка изображения…'), 'gal_dica': ('Prévia: botão direito arrasta, rolagem dá zoom', 'Preview: right-drag to move, scroll to zoom', 'Vista previa: arrastra con el botón derecho, rueda para zoom', 'Превью: тяните правой кнопкой, колесо — масштаб'), 'gal_centro': ('Centralizar', 'Center', 'Centrar', 'По центру')})
for _i, _l in enumerate(("pt_BR", "en", "es", "ru")):
    TRANSLATIONS[_l].update({k: v[_i] for k, v in NOVOS.items()})


NOVOS.update({'pv_mover': ('✋ Mover', '✋ Move', '✋ Mover', '✋ Двигать'), 'pv_cortar': ('✂ Recortar', '✂ Crop', '✂ Recortar', '✂ Обрезать'), 'pv_luz': ('💡 Luz', '💡 Light', '💡 Luz', '💡 Свет'), 'gal_dica': ('Na prévia: arraste para usar a ferramenta, rolagem dá zoom', 'On the preview: drag to use the tool, scroll to zoom', 'En la vista previa: arrastra para usar la herramienta, rueda para zoom', 'На превью: тяните для инструмента, колесо — масштаб')})
for _i, _l in enumerate(("pt_BR", "en", "es", "ru")):
    TRANSLATIONS[_l].update({k: v[_i] for k, v in NOVOS.items()})

LANG_CODES = ("pt_BR", "en", "es", "ru")
LANG_LABEL_KEYS = {"pt_BR": "lang_pt", "en": "lang_en", "es": "lang_es", "ru": "lang_ru"}


@contextlib.contextmanager
def _pixels_reais():
    """Sem isso o Windows com escala 125%/150% informa uma resolução menor."""
    antigo = None
    try:
        definir = ctypes.windll.user32.SetThreadDpiAwarenessContext
        definir.restype = definir_tipo = ctypes.c_void_p
        definir.argtypes = [definir_tipo]
        antigo = definir(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass  # Windows antigo
    try:
        yield
    finally:
        if antigo:
            definir(antigo)


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", ctypes.c_ulong),
    ]


MONITORINFOF_PRIMARY = 0x1


def enumerar_monitores():
    with _pixels_reais():
        return _enumerar_monitores()


def _enumerar_monitores():
    user32 = ctypes.windll.user32
    monitores = []

    def _callback(hmon, _hdc, _lprect, _data):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(wintypes.HMONITOR(hmon), ctypes.byref(mi)):
            w = mi.rcMonitor.right - mi.rcMonitor.left
            h = mi.rcMonitor.bottom - mi.rcMonitor.top
            monitores.append({
                "hmon": int(hmon),
                "x": int(mi.rcMonitor.left),
                "y": int(mi.rcMonitor.top),
                "w": int(w),
                "h": int(h),
                "primary": bool(mi.dwFlags & MONITORINFOF_PRIMARY),
            })
        return 1

    MONITORENUMPROC = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM
    )
    try:
        user32.EnumDisplayMonitors(0, 0, MONITORENUMPROC(_callback), 0)
    except Exception:
        pass
    if not monitores:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
        w = int(user32.GetSystemMetrics(0))
        h = int(user32.GetSystemMetrics(1))
        monitores.append({"hmon": 0, "x": 0, "y": 0, "w": w, "h": h, "primary": True})
    return monitores


def virtual_screen_size():
    with _pixels_reais():
        return _tela_virtual()


def _tela_virtual():
    user32 = ctypes.windll.user32
    try:
        x = int(user32.GetSystemMetrics(76))
        y = int(user32.GetSystemMetrics(77))
        w = int(user32.GetSystemMetrics(78))
        h = int(user32.GetSystemMetrics(79))
        if w > 0 and h > 0:
            return x, y, w, h
    except Exception:
        pass
    return 0, 0, 1920, 1080


def _aplicar_temperatura(img, temp):
    if abs(temp) < 0.01:
        return img
    r, g, b = img.split()
    if temp > 0:
        r = r.point(lambda p: _clamp(int(p + 40 * temp), 0, 255))
        b = b.point(lambda p: _clamp(int(p - 40 * temp), 0, 255))
    else:
        t = -temp
        r = r.point(lambda p: _clamp(int(p - 40 * t), 0, 255))
        b = b.point(lambda p: _clamp(int(p + 40 * t), 0, 255))
    return Image.merge("RGB", (r, g, b))


def _aplicar_vinheta(img, strength):
    if strength < 0.01:
        return img
    w, h = img.size
    cx, cy = w / 2, h / 2
    max_dist = math.sqrt(cx * cx + cy * cy) or 1
    step = 3 if w * h > 1_500_000 else (2 if w * h > 600_000 else 1)
    mask = Image.new("L", (w, h), 0)
    px = mask.load()
    for y in range(0, h, step):
        for x in range(0, w, step):
            d = math.sqrt((x - cx) ** 2 + (y - cy) ** 2) / max_dist
            v = int(255 * (1.0 - strength * (d ** 1.6)))
            v = _clamp(v, 0, 255)
            for dy in range(step):
                for dx in range(step):
                    if y + dy < h and x + dx < w:
                        px[x + dx, y + dy] = v
    black = Image.new("RGB", (w, h), (0, 0, 0))
    return Image.composite(img, black, mask)


def _aplicar_grain(img, amount):
    if amount < 0.01:
        return img
    import random
    w, h = img.size
    gw, gh = max(1, w // 2), max(1, h // 2)
    noise = Image.new("RGB", (gw, gh))
    px = noise.load()
    amp = int(28 * amount)
    rng = random.Random(42)
    for y in range(gh):
        for x in range(gw):
            v = rng.randint(-amp, amp)
            px[x, y] = (128 + v, 128 + v, 128 + v)
    noise = noise.resize((w, h), Image.Resampling.BILINEAR)
    return Image.blend(img, noise, amount * 0.35)


def _aplicar_chroma(img, amount):
    if amount < 0.01:
        return img
    r, g, b = img.split()
    shift = max(1, int(4 * amount))
    r2 = Image.new("L", img.size, 0)
    b2 = Image.new("L", img.size, 0)
    r2.paste(r, (shift, 0))
    b2.paste(b, (-shift, 0))
    return Image.merge("RGB", (r2, g, b2))


def _aplicar_blur_bordas(img, amount):
    if amount < 0.01:
        return img
    w, h = img.size
    blurred = img.filter(ImageFilter.GaussianBlur(radius=2 + 10 * amount))
    mask = Image.new("L", (w, h), 0)
    cx, cy = w / 2, h / 2
    max_d = math.sqrt(cx * cx + cy * cy) or 1
    step = 2 if w * h > 1_000_000 else 1
    px = mask.load()
    for y in range(0, h, step):
        for x in range(0, w, step):
            d = math.sqrt((x - cx) ** 2 + (y - cy) ** 2) / max_d
            v = int(255 * min(1.0, max(0.0, (d - 0.35) / 0.65) * amount * 1.4))
            for dy in range(step):
                for dx in range(step):
                    if y + dy < h and x + dx < w:
                        px[x + dx, y + dy] = v
    return Image.composite(blurred, img, mask)


def _aplicar_curvas(img, sombra, meios, altas):
    if abs(sombra) < 0.02 and abs(meios) < 0.02 and abs(altas) < 0.02:
        return img

    def lut(p):
        x = p / 255.0
        if x < 0.33:
            t = x / 0.33
            x = x + sombra * 0.15 * (1 - t)
        elif x < 0.66:
            t = (x - 0.33) / 0.33
            x = x + meios * 0.12 * math.sin(t * math.pi)
        else:
            t = (x - 0.66) / 0.34
            x = x + altas * 0.15 * t
        return _clamp(int(x * 255), 0, 255)

    return img.point(lut)


def _aplicar_hdr_ish(img, amount):
    if amount < 0.01:
        return img
    return _aplicar_curvas(img, sombra=0.7 * amount, meios=0.15 * amount, altas=-0.35 * amount)


def _aplicar_filtro_cor(img, modo):
    if modo == "sepia":
        return ImageOps.colorize(ImageOps.grayscale(img), "#3B2F1E", "#F3E9D2")
    if modo == "bw":
        return ImageOps.grayscale(img).convert("RGB")
    return img


def _aplicar_marca(img, texto, opacidade):
    if not texto or opacidade < 0.02:
        return img
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    try:
        font = ImageFont.truetype("segoeui.ttf", max(14, base.size[0] // 40))
    except Exception:
        font = ImageFont.load_default()
    alpha = int(255 * _clamp(opacidade, 0, 1))
    margin = max(8, base.size[0] // 80)
    try:
        bbox = draw.textbbox((0, 0), texto, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        tw, th = len(texto) * 8, 14
    x = base.size[0] - tw - margin
    y = base.size[1] - th - margin
    draw.text((x, y), texto, font=font, fill=(255, 255, 255, alpha))
    return Image.alpha_composite(base, overlay).convert("RGB")


def _aplicar_luzes(img, luzes):
    if not luzes:
        return img
    w, h = img.size
    base = img.convert("RGB")
    halo_total = Image.new("RGB", (w, h), (0, 0, 0))
    menor_lado = max(1, min(w, h))

    for luz in luzes:
        cx = int(luz["x"] * w)
        cy = int(luz["y"] * h)
        raio = max(12, int(luz.get("raio", 0.15) * menor_lado))
        intens = _clamp(float(luz.get("intensidade", 0.6)), 0.05, 1.0)
        cor = (
            int(luz.get("r", 255)),
            int(luz.get("g", 200)),
            int(luz.get("b", 80)),
        )

        nucleo = Image.new("L", (w, h), 0)
        draw_n = ImageDraw.Draw(nucleo)
        r_nucleo = max(3, int(raio * 0.14))
        draw_n.ellipse(
            (cx - r_nucleo, cy - r_nucleo, cx + r_nucleo, cy + r_nucleo),
            fill=int(255 * min(1.0, intens * 0.9)),
        )
        nucleo = nucleo.filter(ImageFilter.GaussianBlur(radius=max(4, raio * 0.22)))

        halo = Image.new("L", (w, h), 0)
        draw_h = ImageDraw.Draw(halo)
        r_halo = max(6, int(raio * 0.45))
        draw_h.ellipse(
            (cx - r_halo, cy - r_halo, cx + r_halo, cy + r_halo),
            fill=int(180 * intens),
        )
        halo = halo.filter(ImageFilter.GaussianBlur(radius=max(12, raio * 0.65)))

        mascara = ImageChops.lighter(halo, nucleo)
        camada_cor = Image.new("RGB", (w, h), cor)
        luz_atual = Image.composite(camada_cor, Image.new("RGB", (w, h), (0, 0, 0)), mascara)
        halo_total = ImageChops.screen(halo_total, luz_atual)

    return ImageChops.screen(base, halo_total)


ESTILOS = (("Nenhum", "none"), ("Pixel art", "pixel"), ("Vaporwave", "vapor"),
           ("Glitch", "glitch"), ("Pôster / HQ", "poster"), ("Neon", "neon"))

# Só os valores que fogem do padrão; o resto é zerado ao aplicar o preset.
PRESETS = {
    "🎬 Cinema": dict(contraste=1.15, saturacao=0.9, temp=0.15, vinheta=0.45, grain=0.15, sombra=-0.15),
    "🌆 Vaporwave": dict(estilo="vapor", chroma=0.3, vinheta=0.25),
    "👾 Retrô 8-bit": dict(estilo="pixel", saturacao=1.25),
    "💀 Glitch": dict(estilo="glitch", contraste=1.2, chroma=0.5, grain=0.2),
    "💥 HQ": dict(estilo="poster", saturacao=1.35),
    "⚡ Neon": dict(estilo="neon", vinheta=0.3),
    "📼 Foto antiga": dict(filtro="sepia", grain=0.4, vinheta=0.55, contraste=0.9),
    "🖤 Noir": dict(filtro="bw", contraste=1.35, vinheta=0.6, grain=0.25),
}


def _aplicar_estilo(img, estilo):
    w, h = img.size
    if estilo == "pixel":
        bloco = max(2, w // 240)
        peq = img.resize((max(1, w // bloco), max(1, h // bloco)), Image.Resampling.BOX)
        peq = peq.quantize(32).convert("RGB")
        return peq.resize((w, h), Image.Resampling.NEAREST)
    if estilo == "vapor":
        cor = ImageOps.colorize(ImageOps.grayscale(img), black="#1b0a4a", mid="#d6409f", white="#7ff6ff")
        return Image.blend(img, cor, 0.7)
    if estilo == "glitch":
        rnd = random.Random(7)  # semente fixa: prévia igual ao resultado
        r, g, b = img.split()
        desl = max(1, w // 120)
        out = Image.merge("RGB", (ImageChops.offset(r, desl, 0), g, ImageChops.offset(b, -desl, 0)))
        for _ in range(14):
            y = rnd.randrange(h)
            alt = rnd.randint(max(1, h // 200), max(2, h // 30))
            faixa = out.crop((0, y, w, min(h, y + alt)))
            out.paste(ImageChops.offset(faixa, rnd.randint(-w // 15, w // 15), 0), (0, y))
        return out
    if estilo == "poster":
        liso = img.filter(ImageFilter.MedianFilter(5))
        bordas = ImageOps.grayscale(liso).filter(ImageFilter.FIND_EDGES)
        traco = bordas.point(lambda v: 0 if v > 28 else 255).convert("RGB")
        return ImageChops.multiply(ImageOps.posterize(liso, 3), traco)
    if estilo == "neon":
        bordas = img.filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.FIND_EDGES)
        bordas = ImageEnhance.Color(ImageEnhance.Brightness(bordas).enhance(3.0)).enhance(2.0)
        brilho = bordas.filter(ImageFilter.GaussianBlur(max(2, w // 200)))
        return ImageChops.screen(ImageChops.screen(bordas, brilho), ImageEnhance.Brightness(img).enhance(0.18))
    return img


class WallpaperApp:
    CONFIG_PADRAO = {
        "largura": None, "altura": None, "brilho": 1.0, "contraste": 1.0, "saturacao": 1.0,
        "modo": "recortar", "nitidez": True, "caminho_imagem": None, "idioma": "pt_BR",
        "temperatura": 0.0, "vinheta": 0.0, "grain": 0.0, "chroma": 0.0, "blur_borda": 0.0,
        "hdr": 0.0, "sombra": 0.0, "meios": 0.0, "altas": 0.0, "filtro": "none",
        "rotacao": 0, "espelhar_h": False, "espelhar_v": False, "textura": 0.0,
        "marca_texto": "", "marca_op": 0.5, "luzes": [], "luz_raio": 0.18,
        "luz_intensidade": 0.65, "luz_cor": "#FFB84D", "mon_modo": "all", "geom": None,
        "favoritos": [], "estilo": "none", "sons": True, "zoom": 1.0, "foco": [0.5, 0.5],
    }

    TEMA = {
        "bg_janela": "#14070F", "bg_cartao": "#250E1C", "borda_cartao": "#7A2450",
        "bg_input": "#3A152B", "texto_principal": "#FFE8F3", "texto_secundario": "#D59AB7",
        "acento": "#E8327F", "acento_hover": "#FF5C9F", "acento_sec": "#4A1A36",
        "acento_sec_hover": "#6B234C", "preview_bg": "#0B0308",
        "status_ok": "#FF9CCB", "status_erro": "#FF4D5E",
    }

    def __init__(self, root: tk.Tk):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Gleyson.AjustadorWallpaperHD.App"
            )
        except Exception:
            pass

        self.root = root
        self.root.minsize(520, 640)
        self.root.configure(bg=self.TEMA["bg_janela"])

        self._icone_normal = None
        self._icone_multi = None
        self._aplicar_icone_janela()

        self.config = self._carregar_config()
        idioma = self.config.get("idioma") or "pt_BR"
        if idioma not in TRANSLATIONS:
            idioma = "pt_BR"
        self.idioma = idioma

        self.caminho_imagem_escolhida = self.config.get("caminho_imagem")
        if self.caminho_imagem_escolhida and not os.path.isfile(self.caminho_imagem_escolhida):
            self.caminho_imagem_escolhida = None

        self._lock = threading.Lock()
        self._job_id = 0
        self._job_cancel = False
        self._aplicando = False
        self._foto_preview_tk = None
        self._mostrar_antes = False
        self._timer_rt = None
        self._widgets_texto = {}
        self._luzes = list(self.config.get("luzes") or [])
        self._drag_luz_idx = None
        self._monitores = []
        self._mon_signature = ""
        self._monitor_sel = 0
        self._luz_cor_hex = str(self.config.get("luz_cor") or "#FFB84D")

        self.var_modo = tk.StringVar(value=str(self.config.get("modo") or "recortar"))
        self.var_nitidez = tk.BooleanVar(value=bool(self.config.get("nitidez", True)))
        self.var_filtro = tk.StringVar(value=str(self.config.get("filtro") or "none"))
        self.var_rotacao = tk.IntVar(value=int(self.config.get("rotacao") or 0))
        self.var_esp_h = tk.BooleanVar(value=bool(self.config.get("espelhar_h")))
        self.var_esp_v = tk.BooleanVar(value=bool(self.config.get("espelhar_v")))
        self.var_mon_modo = tk.StringVar(value=str(self.config.get("mon_modo") or "all"))
        self.var_marca = tk.StringVar(value=str(self.config.get("marca_texto") or ""))

        geom = self.config.get("geom")
        if geom and isinstance(geom, str):
            try:
                self.root.geometry(geom)
            except Exception:
                self.root.geometry("560x860")
        else:
            self.root.geometry("560x860")

        self.var_estilo = tk.StringVar(value=str(self.config.get("estilo") or "none"))
        self._zoom = float(self.config.get("zoom") or 1.0)
        self._foco = list(self.config.get("foco") or [0.5, 0.5])
        self._arrasto, self._rect = None, (0, 0, PREVIEW_W, PREVIEW_H)
        self.var_ferramenta = tk.StringVar(value="mover")
        self._construir_ui()
        self._build_tab_magica()
        self._manual = self._auto = None
        self._iniciar_extras()
        self._build_tab_galeria()
        self.root.bind_all("<MouseWheel>", self._rolar_aba, add="+")
        self.notebook.bind("<<NotebookTabChanged>>", self._mudou_aba)
        # reserva o rodapé primeiro: em janela baixa quem encolhe são as abas
        self.progress.master.pack_configure(side="bottom", before=self.notebook)
        self._aplicar_valores_salvos()
        self._atualizar_textos()
        self._refresh_monitores(silencioso=True)
        self.root.after(200, self.atualizar_preview)
        self.root.after(1500, lambda: self.verificar_atualizacao(silencioso=True))
        self.root.after(3000, self._poll_monitores)
        self.root.protocol("WM_DELETE_WINDOW", self._ao_fechar)
        self._bind_atalhos()
        self._setup_dnd()

    def t(self, key, **kw):
        tab = TRANSLATIONS.get(self.idioma) or TRANSLATIONS["pt_BR"]
        s = tab.get(key) or TRANSLATIONS["pt_BR"].get(key, key)
        if kw:
            try:
                return s.format(**kw)
            except Exception:
                return s
        return s

    def _on_idioma(self, _e=None):
        try:
            idx = self.combo_idioma.current()
            if 0 <= idx < len(LANG_CODES):
                novo = LANG_CODES[idx]
                if novo != self.idioma:
                    self.idioma = novo
                    self._salvar_config()
                    self._atualizar_textos()
                    self.atualizar_preview()
        except Exception:
            pass

    def _atualizar_textos(self):
        try:
            self.notebook.tab(4, text=self.t("tab_magica"))
            self.notebook.tab(5, text=self.t("tab_galeria"))
            sel = self._monitor_sel
            self._refresh_monitores(silencioso=True)
            self.lst_mon.selection_clear(0, tk.END)
            self.lst_mon.selection_set(sel)
            self._monitor_sel = sel
        except Exception:
            pass
        self.root.title(f"{self.t('app_title')} v{APP_VERSION}")
        for key, w in self._widgets_texto.items():
            try:
                if key == "lbl_arquivo":
                    if self.caminho_imagem_escolhida:
                        w.config(
                            text=self.t("arquivo_prefixo", nome=os.path.basename(self.caminho_imagem_escolhida)),
                            fg=self.TEMA["texto_principal"],
                        )
                    else:
                        w.config(text=self.t("fonte_atual"), fg=self.TEMA["texto_secundario"])
                else:
                    w.config(text=self.t(key))
            except Exception:
                pass
        if hasattr(self, "notebook"):
            try:
                self.notebook.tab(0, text=self.t("tab_base"))
                self.notebook.tab(1, text=self.t("tab_efeitos"))
                self.notebook.tab(2, text=self.t("tab_luzes"))
                self.notebook.tab(3, text=self.t("tab_monitores"))
            except Exception:
                pass
        if hasattr(self, "combo_idioma"):
            labels = [self.t(LANG_LABEL_KEYS[c]) for c in LANG_CODES]
            self.combo_idioma["values"] = labels
            try:
                self.combo_idioma.current(LANG_CODES.index(self.idioma))
            except ValueError:
                self.combo_idioma.current(0)
        self._set_status(self.t("status_pronto"))

    def _cfg_path(self):
        return os.path.join(_pasta_config(), "config.json")

    def _carregar_config(self):
        dados = dict(self.CONFIG_PADRAO)
        p = self._cfg_path()
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    lido = json.load(f)
                if isinstance(lido, dict):
                    for k in self.CONFIG_PADRAO:
                        if k in lido:
                            dados[k] = lido[k]
            except Exception:
                pass
        return dados

    def _salvar_config(self):
        try:
            self.config["brilho"] = float(self.slider_brilho.get())
            self.config["contraste"] = float(self.slider_contraste.get())
            self.config["saturacao"] = float(self.slider_saturacao.get())
            self.config["modo"] = self.var_modo.get()
            self.config["nitidez"] = bool(self.var_nitidez.get())
            self.config["caminho_imagem"] = self.caminho_imagem_escolhida
            self.config["idioma"] = self.idioma
            self.config["temperatura"] = float(self.slider_temp.get())
            self.config["vinheta"] = float(self.slider_vinheta.get())
            self.config["grain"] = float(self.slider_grain.get())
            self.config["chroma"] = float(self.slider_chroma.get())
            self.config["blur_borda"] = float(self.slider_blur.get())
            self.config["hdr"] = float(self.slider_hdr.get())
            self.config["sombra"] = float(self.slider_sombra.get())
            self.config["meios"] = float(self.slider_meios.get())
            self.config["altas"] = float(self.slider_altas.get())
            self.config["filtro"] = self.var_filtro.get()
            self.config["estilo"] = self.var_estilo.get()
            self.config["zoom"], self.config["foco"] = self._zoom, list(self._foco)
            self.config["rotacao"] = int(self.var_rotacao.get())
            self.config["espelhar_h"] = bool(self.var_esp_h.get())
            self.config["espelhar_v"] = bool(self.var_esp_v.get())
            self.config["textura"] = float(self.slider_textura.get())
            self.config["marca_texto"] = self.var_marca.get()
            self.config["marca_op"] = float(self.slider_marca_op.get())
            self.config["luzes"] = self._luzes
            self.config["luz_raio"] = float(self.slider_luz_raio.get())
            self.config["luz_intensidade"] = float(self.slider_luz_int.get())
            self.config["luz_cor"] = self._luz_cor_hex
            self.config["mon_modo"] = self.var_mon_modo.get()
            try:
                self.config["geom"] = self.root.geometry()
            except Exception:
                pass
            res = self._ler_res()
            if res:
                self.config["largura"], self.config["altura"] = res
        except Exception:
            pass
        try:
            with open(self._cfg_path(), "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def _aplicar_valores_salvos(self):
        def s(slider, key, default=0.0):
            try:
                slider.set(float(self.config.get(key, default)))
            except Exception:
                slider.set(default)

        s(self.slider_brilho, "brilho", 1.0)
        s(self.slider_contraste, "contraste", 1.0)
        s(self.slider_saturacao, "saturacao", 1.0)
        s(self.slider_temp, "temperatura", 0.0)
        s(self.slider_vinheta, "vinheta", 0.0)
        s(self.slider_grain, "grain", 0.0)
        s(self.slider_chroma, "chroma", 0.0)
        s(self.slider_blur, "blur_borda", 0.0)
        s(self.slider_hdr, "hdr", 0.0)
        s(self.slider_sombra, "sombra", 0.0)
        s(self.slider_meios, "meios", 0.0)
        s(self.slider_altas, "altas", 0.0)
        s(self.slider_textura, "textura", 0.0)
        s(self.slider_marca_op, "marca_op", 0.5)
        s(self.slider_luz_raio, "luz_raio", 0.18)
        s(self.slider_luz_int, "luz_intensidade", 0.65)
        try:
            self.btn_cor_luz.config(bg=self._luz_cor_hex)
        except Exception:
            pass

    def _ao_fechar(self):
        if self._timer_rt:
            try:
                self.root.after_cancel(self._timer_rt)
            except Exception:
                pass
        self._job_cancel = True
        self._salvar_config()
        self.root.destroy()

    def _aplicar_icone_janela(self):
        png = _caminho_recurso("Editor_wallpapericon.png")
        ico = _caminho_recurso("Editor_wallpapericon.ico")
        if os.path.isfile(ico):
            try:
                self.root.iconbitmap(ico)
            except Exception:
                pass
        if os.path.isfile(png):
            try:
                with Image.open(png) as im:
                    im = im.convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, format="PNG")
                    self._icone_normal = tk.PhotoImage(data=buf.getvalue())
                    r, g, b, a = im.split()
                    g = g.point(lambda p: min(255, int(p * 1.2 + 40)))
                    b = b.point(lambda p: int(p * 0.7))
                    im2 = Image.merge("RGBA", (r, g, b, a))
                    buf2 = io.BytesIO()
                    im2.save(buf2, format="PNG")
                    self._icone_multi = tk.PhotoImage(data=buf2.getvalue())
                    self.root.iconphoto(True, self._icone_normal)
            except Exception:
                pass

    def _atualizar_icone_multi(self):
        n = len(self._monitores)
        ic = self._icone_multi if n > 1 and self._icone_multi else self._icone_normal
        if ic:
            try:
                self.root.iconphoto(True, ic)
            except Exception:
                pass

    def _btn(self, parent, text, cmd, primary=False, **kw):
        bg = self.TEMA["acento"] if primary else self.TEMA["acento_sec"]
        hover = self.TEMA["acento_hover"] if primary else self.TEMA["acento_sec_hover"]
        return tk.Button(
            parent, text=text, command=cmd, bg=bg, fg=self.TEMA["texto_principal"],
            activebackground=hover, activeforeground=self.TEMA["texto_principal"],
            relief="flat", bd=0, font=("Segoe UI", 8, "bold"), cursor="hand2",
            padx=kw.get("padx", 10), pady=kw.get("pady", 4),
        )

    def _slider_row(self, parent, from_, to, resolution, command=None):
        row = tk.Frame(parent, bg=self.TEMA["bg_cartao"])
        row.pack(fill="x", pady=1)
        lbl = tk.Label(row, text="", width=18, anchor="w", font=("Segoe UI", 8),
                       bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"])
        lbl.pack(side="left")
        val = tk.Label(row, text="0.00", width=5, anchor="e", font=("Segoe UI", 8, "bold"),
                       bg=self.TEMA["bg_cartao"], fg=self.TEMA["acento"])
        val.pack(side="right", padx=2)

        def on_move(v):
            try:
                val.config(text=f"{float(v):.2f}")
            except Exception:
                pass
            if command:
                command(v)

        sc = tk.Scale(
            row, from_=from_, to=to, resolution=resolution, orient="horizontal",
            showvalue=False, bg=self.TEMA["bg_cartao"], troughcolor=self.TEMA["bg_input"],
            activebackground=self.TEMA["acento"], highlightthickness=0, bd=0, command=on_move,
        )
        sc.pack(side="left", fill="x", expand=True, padx=4)
        return sc, lbl, val

    def _set_status(self, text, tipo="normal"):
        if tipo in ("ok", "erro"):
            self._som(tipo)
        cor = self.TEMA["texto_secundario"]
        if tipo == "ok":
            cor = self.TEMA["status_ok"]
        elif tipo == "erro":
            cor = self.TEMA["status_erro"]
        try:
            self.lbl_status.config(text=text, fg=cor)
        except Exception:
            pass

    def _set_progress(self, pct):
        try:
            if pct is None:
                self.progress["value"] = 0
            else:
                self.progress["value"] = _clamp(pct, 0, 100)
        except Exception:
            pass

    def _construir_ui(self):
        top = tk.Frame(self.root, bg=self.TEMA["bg_janela"])
        top.pack(fill="x", padx=12, pady=(10, 4))
        lbl_lang = tk.Label(top, text="", font=("Segoe UI", 8), bg=self.TEMA["bg_janela"],
                            fg=self.TEMA["texto_secundario"])
        lbl_lang.pack(side="left")
        self._widgets_texto["card_idioma"] = lbl_lang

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("TNotebook", background=self.TEMA["bg_janela"], borderwidth=0)
        style.configure("TNotebook.Tab", background=self.TEMA["bg_cartao"],
                        foreground=self.TEMA["texto_principal"], padding=[7, 4],
                        font=("Segoe UI", 9, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", self.TEMA["acento"])],
                  foreground=[("selected", self.TEMA["texto_principal"])])
        style.configure("Lang.TCombobox", fieldbackground=self.TEMA["bg_input"],
                        background=self.TEMA["bg_input"], foreground=self.TEMA["texto_principal"])
        style.map("Lang.TCombobox", fieldbackground=[("readonly", self.TEMA["bg_input"])],
                  foreground=[("readonly", self.TEMA["texto_principal"])])
        for est in ("TNotebook", "TNotebook.Tab", "TProgressbar", "Lang.TCombobox"):
            style.configure(est, bordercolor=self.TEMA["borda_cartao"],
                            lightcolor=self.TEMA["borda_cartao"], darkcolor=self.TEMA["borda_cartao"])
        style.configure("Vertical.TScrollbar", background=self.TEMA["acento_sec"],
                        troughcolor=self.TEMA["bg_input"], bordercolor=self.TEMA["borda_cartao"],
                        arrowcolor=self.TEMA["texto_principal"], lightcolor=self.TEMA["acento_sec"],
                        darkcolor=self.TEMA["acento_sec"])
        style.configure("TProgressbar", troughcolor=self.TEMA["bg_input"],
                        background=self.TEMA["acento"], thickness=6)

        self.combo_idioma = ttk.Combobox(top, state="readonly", width=20, style="Lang.TCombobox",
                                         font=("Segoe UI", 9))
        self.combo_idioma.pack(side="right")
        self.combo_idioma.bind("<<ComboboxSelected>>", self._on_idioma)

        prev_frame = tk.Frame(self.root, bg=self.TEMA["bg_cartao"],
                              highlightbackground=self.TEMA["borda_cartao"], highlightthickness=1)
        prev_frame.pack(fill="x", padx=12, pady=6)

        self.canvas_preview = tk.Canvas(
            prev_frame, width=PREVIEW_W, height=PREVIEW_H,
            bg=self.TEMA["preview_bg"], highlightthickness=0, cursor="crosshair",
        )
        self.canvas_preview.pack(side="left", padx=8, pady=8)
        self.canvas_preview.bind("<Button-1>", self._previa_press)
        self.canvas_preview.bind("<B1-Motion>", self._previa_mover)
        self.canvas_preview.bind("<ButtonRelease-1>", self._previa_soltar)
        self.canvas_preview.bind("<Double-Button-1>", self._luz_dbl)

        barra = tk.Frame(self.root, bg=self.TEMA["bg_janela"])
        barra.pack(fill="x", padx=12)
        for chave in ("mover", "cortar", "luz"):
            rb = tk.Radiobutton(barra, variable=self.var_ferramenta, value=chave, indicatoron=False,
                                bg=self.TEMA["acento_sec"], fg=self.TEMA["texto_principal"],
                                selectcolor=self.TEMA["acento"], relief="flat", padx=6, pady=2,
                                font=("Segoe UI", 8, "bold"))
            rb.pack(side="left", padx=(0, 3))
            self._widgets_texto["pv_" + chave] = rb
        for texto, cmd in (("⟲", self._centralizar), ("⇅", lambda: self._virar(self.var_esp_v)),
                           ("⇋", lambda: self._virar(self.var_esp_h)), ("↻", self._girar),
                           ("+", lambda: self._dar_zoom(1.2)), ("−", lambda: self._dar_zoom(1 / 1.2))):
            self._btn(barra, texto, cmd, padx=7).pack(side="right", padx=1)

        prev_side = tk.Frame(prev_frame, bg=self.TEMA["bg_cartao"])
        prev_side.pack(side="left", fill="both", expand=True, padx=8, pady=8)

        self.lbl_arquivo = tk.Label(prev_side, text="", font=("Segoe UI", 8),
                                    bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_secundario"],
                                    wraplength=105, justify="left")
        self.lbl_arquivo.pack(anchor="w")
        self._widgets_texto["lbl_arquivo"] = self.lbl_arquivo

        bf = tk.Frame(prev_side, bg=self.TEMA["bg_cartao"])
        bf.pack(anchor="w", pady=6)
        self.btn_escolher = self._btn(bf, "", self.selecionar_arquivo)
        self.btn_escolher.pack(fill="x", pady=2)
        self._widgets_texto["btn_escolher"] = self.btn_escolher
        self.btn_usar = self._btn(bf, "", self.usar_wallpaper_atual)
        self.btn_usar.pack(fill="x", pady=2)
        self._widgets_texto["btn_usar_atual"] = self.btn_usar
        self.btn_comparar = self._btn(bf, "", lambda: None)
        self.btn_comparar.pack(fill="x", pady=2)
        self._widgets_texto["btn_comparar"] = self.btn_comparar
        self.btn_comparar.bind("<ButtonPress-1>", lambda e: self._toggle_antes(True))
        self.btn_comparar.bind("<ButtonRelease-1>", lambda e: self._toggle_antes(False))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=4)

        self._rolaveis = {}
        tab_base, tab_fx, tab_luz, tab_mon = [self._aba_rolavel() for _ in range(4)]

        self._build_tab_base(tab_base)
        self._build_tab_fx(tab_fx)
        self._build_tab_luz(tab_luz)
        self._build_tab_mon(tab_mon)

        bottom = tk.Frame(self.root, bg=self.TEMA["bg_janela"])
        bottom.pack(fill="x", padx=12, pady=(4, 10))
        self.progress = ttk.Progressbar(bottom, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 6))
        rowb = tk.Frame(bottom, bg=self.TEMA["bg_janela"])
        rowb.pack(fill="x")
        self.btn_aplicar = self._btn(rowb, "", self.iniciar_aplicacao, primary=True, padx=14, pady=8)
        self.btn_aplicar.pack(side="left", fill="x", expand=True)
        self._widgets_texto["btn_aplicar"] = self.btn_aplicar
        self.btn_exportar = self._btn(rowb, "", self.exportar_imagem, padx=10, pady=8)
        self.btn_exportar.pack(side="left", padx=(6, 0))
        self._widgets_texto["btn_exportar"] = self.btn_exportar
        self.btn_update = self._btn(rowb, "", lambda: self.verificar_atualizacao(silencioso=False), padx=8, pady=8)
        self.btn_update.pack(side="left", padx=(6, 0))
        self._widgets_texto["btn_update"] = self.btn_update
        self.btn_cancelar = self._btn(rowb, "", self.cancelar_job, padx=10, pady=8)
        self.btn_cancelar.pack(side="left", padx=(6, 0))
        self._widgets_texto["btn_cancelar"] = self.btn_cancelar
        self.lbl_status = tk.Label(bottom, text="", font=("Segoe UI", 8),
                                   bg=self.TEMA["bg_janela"], fg=self.TEMA["texto_secundario"])
        self.lbl_status.pack(pady=(4, 0))

    def _aba_rolavel(self):
        """Cria uma aba com barra de rolagem e devolve o quadro onde vai o conteúdo."""
        fundo = self.TEMA["bg_janela"]
        aba = tk.Frame(self.notebook, bg=fundo)
        canvas = tk.Canvas(aba, bg=fundo, highlightthickness=0, height=1, yscrollincrement=24)
        sb = ttk.Scrollbar(aba, orient="vertical", command=canvas.yview)
        dentro = tk.Frame(canvas, bg=fundo)
        janela = canvas.create_window((0, 0), window=dentro, anchor="nw")
        dentro.bind("<Configure>", lambda e: canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(janela, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.notebook.add(aba, text="")
        self._rolaveis[str(aba)] = canvas
        return dentro

    def _rolar_aba(self, e):
        widget = str(e.widget)
        # fora das abas (ex.: prévia, que usa a roda para zoom) ou numa lista: não mexe
        if not widget.startswith(str(self.notebook) + ".") or isinstance(e.widget, tk.Listbox):
            return
        canvas = self._rolaveis.get(self.notebook.select())
        if canvas and canvas.yview() != (0.0, 1.0):
            canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")

    def _card(self, parent, title_key=None):
        f = tk.Frame(parent, bg=self.TEMA["bg_cartao"],
                     highlightbackground=self.TEMA["borda_cartao"], highlightthickness=1,
                     padx=10, pady=8)
        f.pack(fill="x", pady=4)
        if title_key:
            lbl = tk.Label(f, text="", font=("Segoe UI", 8, "bold"),
                           bg=self.TEMA["bg_cartao"], fg=self.TEMA["acento"])
            lbl.pack(anchor="w", pady=(0, 4))
            self._widgets_texto[title_key] = lbl
        return f

    def _build_tab_base(self, parent):
        c = self._card(parent, "card_resolucao")
        row = tk.Frame(c, bg=self.TEMA["bg_cartao"])
        row.pack(fill="x")
        self.lbl_largura = tk.Label(row, text="", font=("Segoe UI", 8),
                                    bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_secundario"])
        self.lbl_largura.pack(side="left")
        self._widgets_texto["lbl_largura"] = self.lbl_largura
        self.entrada_largura = tk.Entry(row, width=7, justify="center", bg=self.TEMA["bg_input"],
                                        fg=self.TEMA["texto_principal"], relief="flat",
                                        insertbackground=self.TEMA["texto_principal"],
                                        font=("Segoe UI", 9, "bold"))
        mon_w, mon_h = self._res_primario()
        try:
            lw = int(self.config.get("largura") or mon_w)
        except Exception:
            lw = mon_w
        try:
            lh = int(self.config.get("altura") or mon_h)
        except Exception:
            lh = mon_h
        self.entrada_largura.insert(0, str(_clamp(lw, MIN_RES, MAX_RES)))
        self.entrada_largura.pack(side="left", padx=4, ipady=2)
        self.entrada_largura.bind("<FocusOut>", lambda e: self._on_res())
        self.entrada_largura.bind("<Return>", lambda e: self._on_res())
        self.lbl_altura = tk.Label(row, text="", font=("Segoe UI", 8),
                                   bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_secundario"])
        self.lbl_altura.pack(side="left", padx=(8, 0))
        self._widgets_texto["lbl_altura"] = self.lbl_altura
        self.entrada_altura = tk.Entry(row, width=7, justify="center", bg=self.TEMA["bg_input"],
                                       fg=self.TEMA["texto_principal"], relief="flat",
                                       insertbackground=self.TEMA["texto_principal"],
                                       font=("Segoe UI", 9, "bold"))
        self.entrada_altura.insert(0, str(_clamp(lh, MIN_RES, MAX_RES)))
        self.entrada_altura.pack(side="left", padx=4, ipady=2)
        self.entrada_altura.bind("<FocusOut>", lambda e: self._on_res())
        self.entrada_altura.bind("<Return>", lambda e: self._on_res())
        self.btn_detectar = self._btn(row, "", self.preencher_auto)
        self.btn_detectar.pack(side="right")
        self._widgets_texto["btn_detectar"] = self.btn_detectar

        c2 = self._card(parent, "card_ajustes")
        self.slider_brilho, lbl_b, _ = self._slider_row(c2, SLIDER_MIN, SLIDER_MAX, 0.05, self._on_slider)
        self._widgets_texto["lbl_brilho"] = lbl_b
        self.slider_contraste, lbl_c, _ = self._slider_row(c2, SLIDER_MIN, SLIDER_MAX, 0.05, self._on_slider)
        self._widgets_texto["lbl_contraste"] = lbl_c
        self.slider_saturacao, lbl_s, _ = self._slider_row(c2, SLIDER_MIN, SLIDER_MAX, 0.05, self._on_slider)
        self._widgets_texto["lbl_saturacao"] = lbl_s
        self.btn_reset_base = self._btn(c2, "", self.reset_basicos)
        self.btn_reset_base.pack(anchor="e", pady=4)
        self._widgets_texto["btn_resetar_todos"] = self.btn_reset_base

        c3 = self._card(parent, "card_enquadramento")
        for key, val in (("modo_recortar", "recortar"), ("modo_encaixar", "encaixar"), ("modo_esticar", "esticar")):
            rb = tk.Radiobutton(
                c3, text="", variable=self.var_modo, value=val, command=self._on_opcao,
                bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
                selectcolor=self.TEMA["bg_input"], activebackground=self.TEMA["bg_cartao"],
                font=("Segoe UI", 8), highlightthickness=0,
            )
            rb.pack(anchor="w")
            self._widgets_texto[key] = rb
        self.chk_nitidez = tk.Checkbutton(
            c3, text="", variable=self.var_nitidez, command=self._on_opcao,
            bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
            selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
        )
        self.chk_nitidez.pack(anchor="w", pady=4)
        self._widgets_texto["chk_nitidez"] = self.chk_nitidez

    def _build_tab_fx(self, parent):
        inner = parent

        c = self._card(inner)
        self.slider_temp, lbl, _ = self._slider_row(c, -1.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_temp"] = lbl
        self.slider_vinheta, lbl, _ = self._slider_row(c, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_vinheta"] = lbl
        self.slider_grain, lbl, _ = self._slider_row(c, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_grain"] = lbl
        self.slider_chroma, lbl, _ = self._slider_row(c, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_chroma"] = lbl
        self.slider_blur, lbl, _ = self._slider_row(c, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_blur_borda"] = lbl
        self.slider_textura, lbl, _ = self._slider_row(c, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_textura"] = lbl

        c2 = self._card(inner)
        self.slider_hdr, lbl, _ = self._slider_row(c2, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_hdr"] = lbl
        self.slider_sombra, lbl, _ = self._slider_row(c2, -1.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_sombra"] = lbl
        self.slider_meios, lbl, _ = self._slider_row(c2, -1.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_meios"] = lbl
        self.slider_altas, lbl, _ = self._slider_row(c2, -1.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_altas"] = lbl

        c3 = self._card(inner)
        lblf = tk.Label(c3, text="", font=("Segoe UI", 8, "bold"),
                        bg=self.TEMA["bg_cartao"], fg=self.TEMA["acento"])
        lblf.pack(anchor="w")
        self._widgets_texto["fx_sepias"] = lblf
        for key, val in (("fx_none", "none"), ("fx_sepia", "sepia"), ("fx_bw", "bw")):
            rb = tk.Radiobutton(
                c3, text="", variable=self.var_filtro, value=val, command=self._on_opcao,
                bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
                selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
            )
            rb.pack(anchor="w")
            self._widgets_texto[key] = rb

        c4 = self._card(inner)
        lblr = tk.Label(c4, text="", font=("Segoe UI", 8, "bold"),
                        bg=self.TEMA["bg_cartao"], fg=self.TEMA["acento"])
        lblr.pack(anchor="w")
        self._widgets_texto["fx_rotacao"] = lblr
        row = tk.Frame(c4, bg=self.TEMA["bg_cartao"])
        row.pack(fill="x")
        for key, val in (("fx_rot0", 0), ("fx_rot90", 90), ("fx_rot180", 180), ("fx_rot270", 270)):
            rb = tk.Radiobutton(
                row, text="", variable=self.var_rotacao, value=val, command=self._on_opcao,
                bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
                selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
            )
            rb.pack(side="left", padx=4)
            self._widgets_texto[key] = rb
        self.chk_esp_h = tk.Checkbutton(
            c4, text="", variable=self.var_esp_h, command=self._on_opcao,
            bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
            selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
        )
        self.chk_esp_h.pack(anchor="w")
        self._widgets_texto["fx_espelhar_h"] = self.chk_esp_h
        self.chk_esp_v = tk.Checkbutton(
            c4, text="", variable=self.var_esp_v, command=self._on_opcao,
            bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
            selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
        )
        self.chk_esp_v.pack(anchor="w")
        self._widgets_texto["fx_espelhar_v"] = self.chk_esp_v

        c5 = self._card(inner)
        lblm = tk.Label(c5, text="", font=("Segoe UI", 8, "bold"),
                        bg=self.TEMA["bg_cartao"], fg=self.TEMA["acento"])
        lblm.pack(anchor="w")
        self._widgets_texto["fx_marca"] = lblm
        rowm = tk.Frame(c5, bg=self.TEMA["bg_cartao"])
        rowm.pack(fill="x", pady=2)
        self.lbl_marca_txt = tk.Label(rowm, text="", font=("Segoe UI", 8),
                                      bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_secundario"])
        self.lbl_marca_txt.pack(side="left")
        self._widgets_texto["fx_marca_txt"] = self.lbl_marca_txt
        ent = tk.Entry(rowm, textvariable=self.var_marca, bg=self.TEMA["bg_input"],
                       fg=self.TEMA["texto_principal"], relief="flat",
                       insertbackground=self.TEMA["texto_principal"], font=("Segoe UI", 9))
        ent.pack(side="left", fill="x", expand=True, padx=4, ipady=2)
        ent.bind("<KeyRelease>", lambda e: self._on_slider("0"))
        self.slider_marca_op, lbl, _ = self._slider_row(c5, 0.0, 1.0, 0.05, self._on_slider)
        self._widgets_texto["fx_marca_op"] = lbl

        self.btn_reset_fx = self._btn(inner, "", self.reset_efeitos)
        self.btn_reset_fx.pack(anchor="e", pady=6)
        self._widgets_texto["fx_reset"] = self.btn_reset_fx

    def _build_tab_luz(self, parent):
        c = self._card(parent, "luz_titulo")
        self.lbl_luz_ajuda = tk.Label(c, text="", font=("Segoe UI", 8),
                                      bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_secundario"],
                                      wraplength=480, justify="left")
        self.lbl_luz_ajuda.pack(anchor="w", pady=4)
        self._widgets_texto["luz_ajuda"] = self.lbl_luz_ajuda
        row = tk.Frame(c, bg=self.TEMA["bg_cartao"])
        row.pack(fill="x", pady=4)
        self.lbl_luz_cor = tk.Label(row, text="", font=("Segoe UI", 8),
                                    bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"])
        self.lbl_luz_cor.pack(side="left")
        self._widgets_texto["luz_cor"] = self.lbl_luz_cor
        self.btn_cor_luz = tk.Button(row, text="  ", bg=self._luz_cor_hex, relief="flat",
                                     width=4, command=self._escolher_cor_luz, cursor="hand2")
        self.btn_cor_luz.pack(side="left", padx=8)
        self.slider_luz_raio, lbl, _ = self._slider_row(c, 0.05, 0.5, 0.01, self._on_slider)
        self._widgets_texto["luz_raio"] = lbl
        self.slider_luz_int, lbl, _ = self._slider_row(c, 0.1, 1.0, 0.05, self._on_slider)
        self._widgets_texto["luz_intensidade"] = lbl
        row2 = tk.Frame(c, bg=self.TEMA["bg_cartao"])
        row2.pack(fill="x", pady=6)
        self.btn_luz_add = self._btn(row2, "", self._luz_add_centro)
        self.btn_luz_add.pack(side="left", padx=(0, 6))
        self._widgets_texto["luz_add"] = self.btn_luz_add
        self.btn_luz_limpar = self._btn(row2, "", self._luz_limpar)
        self.btn_luz_limpar.pack(side="left")
        self._widgets_texto["luz_limpar"] = self.btn_luz_limpar

    def _build_tab_mon(self, parent):
        c = self._card(parent, "mon_titulo")
        self.lst_mon = tk.Listbox(
            c, height=5, bg=self.TEMA["bg_input"], fg=self.TEMA["texto_principal"],
            selectbackground=self.TEMA["acento"], relief="flat", font=("Segoe UI", 9),
            highlightthickness=0,
        )
        self.lst_mon.pack(fill="x", pady=4)
        self.lst_mon.bind("<<ListboxSelect>>", self._on_mon_sel)
        self.btn_mon_refresh = self._btn(c, "", lambda: self._refresh_monitores(False))
        self.btn_mon_refresh.pack(anchor="e", pady=4)
        self._widgets_texto["mon_refresh"] = self.btn_mon_refresh
        c2 = self._card(parent, "mon_modo")
        for key, val in (
            ("mon_primary", "primary"), ("mon_all", "all"),
            ("mon_span", "span"), ("mon_per", "per"),
        ):
            rb = tk.Radiobutton(
                c2, text="", variable=self.var_mon_modo, value=val, command=self._salvar_config,
                bg=self.TEMA["bg_cartao"], fg=self.TEMA["texto_principal"],
                selectcolor=self.TEMA["bg_input"], font=("Segoe UI", 8), highlightthickness=0,
            )
            rb.pack(anchor="w")
            self._widgets_texto[key] = rb
        self.btn_mon_aplicar = self._btn(c2, "", lambda: self.iniciar_aplicacao(), primary=True)
        self.btn_mon_aplicar.pack(fill="x", pady=8)
        self._widgets_texto["mon_aplicar_sel"] = self.btn_mon_aplicar

    def _bind_atalhos(self):
        self.root.bind("<Return>", lambda e: None if isinstance(e.widget, tk.Entry) else self.iniciar_aplicacao())
        self.root.bind("<r>", lambda e: None if isinstance(e.widget, tk.Entry) else self.reset_basicos())
        self.root.bind("<R>", lambda e: None if isinstance(e.widget, tk.Entry) else self.reset_basicos())
        self.root.bind("<Control-o>", lambda e: self.selecionar_arquivo())
        self.root.bind("<Control-O>", lambda e: self.selecionar_arquivo())
        self.root.bind("<Control-s>", lambda e: self.exportar_imagem())
        self.root.bind("<Escape>", lambda e: self.cancelar_job())

    def _setup_dnd(self):
        try:
            from tkinterdnd2 import DND_FILES  # type: ignore
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            pass

    def _on_drop(self, event):
        path = event.data
        if path.startswith("{") and path.endswith("}"):
            path = path[1:-1]
        path = path if os.path.isfile(path) else (self.root.tk.splitlist(event.data) or [""])[0]
        if path and os.path.isfile(path):
            self._set_imagem(path)

    def _res_primario(self):
        mons = enumerar_monitores()
        for m in mons:
            if m["primary"]:
                return m["w"], m["h"]
        if mons:
            return mons[0]["w"], mons[0]["h"]
        return 1920, 1080

    def _refresh_monitores(self, silencioso=True):
        self._monitores = enumerar_monitores()
        sig = "|".join(f"{m['x']},{m['y']},{m['w']},{m['h']},{m['primary']}" for m in self._monitores)
        mudou = sig != self._mon_signature and self._mon_signature != ""
        self._mon_signature = sig
        self._atualizar_icone_multi()
        try:
            if not (silencioso or mudou or not self.lst_mon.size()):
                return mudou
            self.lst_mon.delete(0, tk.END)
            for i, m in enumerate(self._monitores):
                tag = f" [{self.t('mon_principal')}]" if m["primary"] else ""
                self.lst_mon.insert(tk.END, f"Monitor {i + 1}: {m['w']}×{m['h']} @ ({m['x']},{m['y']}){tag}")
            if self._monitores:
                self.lst_mon.selection_set(0)
                self._monitor_sel = 0
        except Exception:
            pass
        if mudou and not silencioso:
            if messagebox.askyesno(self.t("app_title"), self.t("mon_mudanca")):
                self.iniciar_aplicacao()
        return mudou

    def _poll_monitores(self):
        try:
            self._refresh_monitores(silencioso=False)
        except Exception:
            pass
        self.root.after(4000, self._poll_monitores)

    def _on_mon_sel(self, _e=None):
        sel = self.lst_mon.curselection()
        if sel:
            self._monitor_sel = int(sel[0])

    def _ler_res(self):
        try:
            w = int(self.entrada_largura.get().strip())
            h = int(self.entrada_altura.get().strip())
            if MIN_RES <= w <= MAX_RES and MIN_RES <= h <= MAX_RES:
                return w, h
        except Exception:
            pass
        return None

    def _on_res(self):
        if self._ler_res():
            self._salvar_config()
            self.atualizar_preview()

    def _build_tab_magica(self):
        t = self.TEMA
        aba = self._aba_rolavel()

        b = self._btn(aba, "", self.surpreender, primary=True)
        b.pack(fill="x", padx=8, pady=(8, 3))
        self._widgets_texto["surpresa"] = b
        b = self._btn(aba, "", self.desfazer_surpresa)
        b.pack(fill="x", padx=8, pady=(0, 6))
        self._widgets_texto["desfazer"] = b

        grade = tk.Frame(aba, bg=t["bg_janela"])
        grade.pack(fill="x", padx=4)
        grade.columnconfigure((0, 1), weight=1)
        for i, nome in enumerate(PRESETS):
            b = self._btn(grade, "", lambda n=nome: self.aplicar_preset(n))
            b.grid(row=i // 2, column=i % 2, sticky="ew", padx=4, pady=3)
            self._widgets_texto[f"pre_{i}"] = b

        estilos = tk.Frame(aba, bg=t["bg_janela"])
        estilos.pack(fill="x", padx=8, pady=8)
        for i, (nome, val) in enumerate(ESTILOS):
            rb = tk.Radiobutton(
                estilos, text="", variable=self.var_estilo, value=val, command=self._on_opcao,
                bg=t["bg_janela"], fg=t["texto_principal"], selectcolor=t["bg_input"],
                highlightthickness=0, font=("Segoe UI", 9),
            )
            rb.grid(row=i // 3, column=i % 3, sticky="w", padx=6)
            self._widgets_texto[f"est_{i}"] = rb

    def _estado_visual(self):
        nomes = ("brilho", "contraste", "saturacao", "temp", "vinheta", "grain", "chroma",
                 "blur", "hdr", "sombra", "meios", "altas", "textura", "marca_op")
        est = {"slider_" + n: float(getattr(self, "slider_" + n).get()) for n in nomes}
        est["var_filtro"] = self.var_filtro.get()
        est["var_estilo"] = self.var_estilo.get()
        return est

    def desfazer_surpresa(self):
        if not self._manual:
            return
        for nome, valor in self._manual.items():
            getattr(self, nome).set(valor)
        self._manual = self._auto = None
        self._on_slider()
        self.root.after(30, lambda: self._som("volta"))

    def aplicar_preset(self, nome):
        # se o visual atual não veio de um preset, foi você que montou: guarda
        atual = self._estado_visual()
        if atual != self._auto:
            self._manual = atual
        marca, rot = self.var_marca.get(), self.var_rotacao.get()
        esp_h, esp_v = self.var_esp_h.get(), self.var_esp_v.get()
        self.reset_efeitos()
        # texto e orientação são do usuário, o preset não mexe
        self.var_marca.set(marca)
        self.var_rotacao.set(rot)
        self.var_esp_h.set(esp_h)
        self.var_esp_v.set(esp_v)
        v = PRESETS[nome]
        for chave in ("brilho", "contraste", "saturacao"):
            getattr(self, "slider_" + chave).set(v.get(chave, 1.0))
        for chave in ("temp", "vinheta", "grain", "chroma", "sombra"):
            getattr(self, "slider_" + chave).set(v.get(chave, 0.0))
        self.var_filtro.set(v.get("filtro", "none"))
        self.var_estilo.set(v.get("estilo", "none"))
        self._auto = self._estado_visual()
        self._on_slider()

    def surpreender(self):
        self.aplicar_preset(random.choice(list(PRESETS)))
        self.slider_temp.set(round(random.uniform(-0.5, 0.5), 2))
        self.slider_vinheta.set(round(random.uniform(0.0, 0.6), 2))
        self._auto = self._estado_visual()
        self._on_slider()
        self.root.after(30, lambda: self._som("magia"))

    def _iniciar_extras(self):
        self.var_sons = tk.BooleanVar(value=bool(self.config.get("sons", True)))
        self._wavs = {}
        try:
            for nome, notas in SONS.items():
                self._wavs[nome] = os.path.join(_pasta_config(), nome + ".wav")
                _criar_wav(self._wavs[nome], notas)
        except OSError:
            pass  # sem permissão de escrita: o app segue mudo
        topo = self.combo_idioma.master
        chk = tk.Checkbutton(topo, variable=self.var_sons, command=self._mudar_sons,
                             bg=self.TEMA["bg_janela"], fg=self.TEMA["texto_principal"],
                             selectcolor=self.TEMA["bg_input"], highlightthickness=0)
        chk.pack(side="right", padx=8)
        self._widgets_texto["sons"] = chk
        banner = tk.Label(self.root, font=("Georgia", 13, "bold italic"),
                          bg=self.TEMA["bg_janela"], fg=self.TEMA["acento_hover"])
        banner.pack(before=topo, pady=(8, 0))
        self._widgets_texto["banner"] = banner
        self.root.bind_all("<ButtonRelease-1>", self._clique, add="+")

    def _mudar_sons(self):
        self.config["sons"] = bool(self.var_sons.get())
        self._salvar_config()

    def _som(self, nome):
        if not self.var_sons.get():
            return
        try:
            import winsound
            winsound.PlaySound(self._wavs[nome], winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:
            pass

    def _clique(self, e):
        if not isinstance(e.widget, (tk.Button, tk.Radiobutton, tk.Checkbutton)):
            return
        self._som("click")
        try:
            fx = tk.Toplevel(self.root)
            fx.overrideredirect(True)
            fx.attributes("-topmost", True)
            fx.attributes("-transparentcolor", "#010101")
            fx.geometry(f"70x70+{e.x_root - 35}+{e.y_root - 35}")
            c = tk.Canvas(fx, width=70, height=70, bg="#010101", highlightthickness=0)
            c.pack()
        except tk.TclError:
            return

        def animar(passo=0):
            if passo > 7:
                fx.destroy()
                return
            c.delete("all")
            raio = 9 + passo * 3
            for k in range(6):
                ang = k * math.pi / 3
                c.create_text(35 + raio * math.cos(ang), 35 + raio * math.sin(ang), text="♥",
                              fill=self.TEMA["acento_hover"], font=("Segoe UI", max(5, 11 - passo)))
            fx.after(28, animar, passo + 1)

        animar()

    def _build_tab_galeria(self):
        t = self.TEMA
        aba = self._aba_rolavel()

        atalhos = tk.Frame(aba, bg=t["bg_janela"])
        atalhos.pack(fill="x", padx=6, pady=4)
        for nome, w, h in ATALHOS_RES:
            self._btn(atalhos, nome, lambda w=w, h=h: self._usar_res(w, h), padx=6).pack(
                side="left", expand=True, fill="x", padx=2)
        b = self._btn(atalhos, "", self._centralizar)
        b.pack(side="left", padx=2)
        self._widgets_texto["gal_centro"] = b
        dica = tk.Label(aba, bg=t["bg_janela"], fg=t["texto_secundario"], font=("Segoe UI", 8))
        dica.pack()
        self._widgets_texto["gal_dica"] = dica

        grade = tk.Frame(aba, bg=t["bg_janela"])
        grade.pack()
        self._miniaturas = []
        for i, (nome, cat, cod) in enumerate(GALERIA):
            b = tk.Button(grade, text=nome, compound="top", bg=t["acento_sec"],
                          fg=t["texto_principal"], relief="flat", cursor="hand2",
                          font=("Segoe UI", 8), command=lambda c=cod: self._abrir_galeria(c))
            b.grid(row=i // 3, column=i % 3, padx=3, pady=3, sticky="nsew")
            self._miniaturas.append(b)

        linha = tk.Frame(aba, bg=t["bg_janela"])
        linha.pack(fill="x", padx=6, pady=3)
        for chave, cmd in (("gal_favoritar", self._favoritar), ("gal_remover", self._desfavoritar)):
            b = self._btn(linha, "", cmd)
            b.pack(side="left", padx=2)
            self._widgets_texto[chave] = b
        self.var_slide = tk.BooleanVar(value=False)
        self._timer_slide = None
        chk = tk.Checkbutton(aba, variable=self.var_slide, command=self._mudar_slide,
                             bg=t["bg_janela"], fg=t["texto_principal"],
                             selectcolor=t["bg_input"], highlightthickness=0)
        chk.pack(anchor="w", padx=6)
        self._widgets_texto["gal_slide"] = chk
        self.lst_fav = tk.Listbox(aba, height=3, bg=t["bg_input"], fg=t["texto_principal"],
                                  relief="flat", highlightthickness=0)
        self.lst_fav.pack(fill="both", expand=True, padx=6, pady=3)
        self.lst_fav.bind("<Double-Button-1>", self._abrir_favorito)
        self._listar_favoritos()

        self.canvas_preview.bind("<ButtonPress-3>", self._arrasto_inicio)
        self.canvas_preview.bind("<B3-Motion>", self._arrasto_mover)
        self.canvas_preview.bind("<MouseWheel>", self._roda_zoom)
        threading.Thread(target=self._carregar_miniaturas, daemon=True).start()

    def _carregar_miniaturas(self):
        for botao, (_n, _c, cod) in zip(self._miniaturas, GALERIA):
            try:
                with Image.open(baixar_galeria(cod)) as im:
                    mini = ImageOps.fit(im.convert("RGB"), (128, 72))
                buf = io.BytesIO()
                mini.save(buf, format="PPM")

                def mostrar(b=botao, d=buf.getvalue()):
                    b.foto = tk.PhotoImage(data=d)  # referência evita que o Tk apague
                    b.config(image=b.foto)

                self.root.after(0, mostrar)
            except Exception:
                pass  # sem internet: o botão fica só com o nome

    def _abrir_galeria(self, codigo):
        self._set_status(self.t("gal_baixando"))

        def worker():
            try:
                caminho = baixar_galeria(codigo)
            except Exception as e:
                self.root.after(0, lambda erro=str(e): self._set_status(erro, "erro"))
                return

            def abrir():
                self._set_imagem(caminho)
                self._set_status(self.t("status_pronto"))

            self.root.after(0, abrir)

        threading.Thread(target=worker, daemon=True).start()

    def _listar_favoritos(self):
        self.lst_fav.delete(0, tk.END)
        for caminho in self.config.get("favoritos", []):
            nome = os.path.splitext(os.path.basename(caminho))[0]
            nome = next((n for n, _c, cod in GALERIA if cod == nome), os.path.basename(caminho))
            self.lst_fav.insert(tk.END, "♥ " + nome)

    def _favoritar(self):
        favs = self.config.setdefault("favoritos", [])
        atual = self.caminho_imagem_escolhida
        if atual and atual not in favs:
            favs.append(atual)
            self._salvar_config()
            self._listar_favoritos()

    def _desfavoritar(self):
        sel = self.lst_fav.curselection()
        if sel:
            del self.config["favoritos"][sel[0]]
            self._salvar_config()
            self._listar_favoritos()

    def _abrir_favorito(self, _e=None):
        sel = self.lst_fav.curselection()
        if sel:
            caminho = self.config["favoritos"][sel[0]]
            if os.path.isfile(caminho):
                self._set_imagem(caminho)

    def _mudar_slide(self):
        if self._timer_slide:
            self.root.after_cancel(self._timer_slide)
            self._timer_slide = None
        if self.var_slide.get():
            self._proximo_slide()

    def _proximo_slide(self):
        favs = [f for f in self.config.get("favoritos", []) if os.path.isfile(f)]
        if favs and not self._aplicando:
            outros = [f for f in favs if f != self.caminho_imagem_escolhida]
            self._set_imagem(random.choice(outros or favs))
            self.iniciar_aplicacao()
        self._timer_slide = self.root.after(10 * 60 * 1000, self._proximo_slide)

    def _usar_res(self, w, h):
        for entrada, valor in ((self.entrada_largura, w), (self.entrada_altura, h)):
            entrada.delete(0, tk.END)
            entrada.insert(0, str(valor))
        self._on_res()

    def _centralizar(self):
        self._zoom, self._foco = 1.0, [0.5, 0.5]
        self._on_slider()

    def _girar(self):
        self.var_rotacao.set((self.var_rotacao.get() - 90) % 360)  # sentido horário
        self._on_opcao()

    def _virar(self, var):
        var.set(not var.get())
        self._on_opcao()

    def _mudou_aba(self, _e=None):
        aba = self.notebook.index(self.notebook.select())
        self.var_ferramenta.set("luz" if aba == 2 else "mover")

    def _visivel(self):
        """Fração da imagem (largura, altura) que aparece no modo recortar."""
        origem, res = self._origem(), self._ler_res() or self._res_primario()
        if not origem:
            return None
        try:
            with Image.open(origem) as im:
                w, h = im.size
                if im.getexif().get(274) in (5, 6, 7, 8):
                    w, h = h, w
        except OSError:
            return None
        if self.var_rotacao.get() in (90, 270):
            w, h = h, w
        escala = max(res[0] / w, res[1] / h) * self._zoom
        return min(1.0, res[0] / escala / w), min(1.0, res[1] / escala / h)

    def _usar_recorte(self):
        if self.var_modo.get() != "recortar":
            self.var_modo.set("recortar")

    def _dar_zoom(self, fator):
        self._usar_recorte()
        self._zoom = _clamp(self._zoom * fator, 1.0, 8.0)
        self._on_slider()

    def _roda_zoom(self, e):
        self._dar_zoom(1.1 if e.delta > 0 else 1 / 1.1)

    def _previa_press(self, e):
        if self.var_ferramenta.get() == "luz":
            self._luz_click(e)
        else:
            self._arrasto = (e.x, e.y)

    def _previa_mover(self, e):
        ferramenta = self.var_ferramenta.get()
        if ferramenta == "luz":
            self._luz_drag(e)
        elif ferramenta == "mover":
            self._arrasto_mover(e)
        elif self._arrasto:
            self.canvas_preview.delete("corte")
            self.canvas_preview.create_rectangle(*self._selecao(e), outline="#fff", width=2,
                                                 dash=(4, 3), tags="corte")

    def _selecao(self, e):
        """Retângulo arrastado, preso à imagem e na proporção do wallpaper."""
        ox, oy, pw, ph = self._rect
        x0 = _clamp(self._arrasto[0], ox, ox + pw)
        y0 = _clamp(self._arrasto[1], oy, oy + ph)
        x1 = _clamp(e.x, ox, ox + pw)
        y1 = _clamp(e.y, oy, oy + ph)
        f = min(1.0, max(abs(x1 - x0) / pw, abs(y1 - y0) / ph))
        w, h = pw * f, ph * f
        x = _clamp(x0 if x1 >= x0 else x0 - w, ox, ox + pw - w)
        y = _clamp(y0 if y1 >= y0 else y0 - h, oy, oy + ph - h)
        return x, y, x + w, y + h

    def _previa_soltar(self, e):
        if self.var_ferramenta.get() == "cortar" and self._arrasto:
            self._cortar(*self._selecao(e))
        self._luz_release(e)
        self._arrasto = None

    def _cortar(self, x0, y0, x1, y1):
        ox, oy, pw, ph = self._rect
        f = (x1 - x0) / pw
        if f < 0.05:
            self.canvas_preview.delete("corte")
            return
        self._usar_recorte()
        antes = self._visivel()
        if not antes:
            return
        self._zoom = _clamp(self._zoom / f, 1.0, 8.0)
        depois = self._visivel()
        for i, ini in enumerate(((x0 - ox) / pw, (y0 - oy) / ph)):
            pos = (1 - antes[i]) * self._foco[i] + ini * antes[i]
            sobra = 1 - depois[i]
            self._foco[i] = _clamp(pos / sobra, 0.0, 1.0) if sobra > 1e-6 else 0.5
        self._on_slider()

    def _arrasto_inicio(self, e):
        self._arrasto = (e.x, e.y)

    def _arrasto_mover(self, e):
        if not self._arrasto:
            return
        self._usar_recorte()
        vis = self._visivel()
        if not vis:
            return
        for i, delta in enumerate((e.x - self._arrasto[0], e.y - self._arrasto[1])):
            sobra = 1 - vis[i]
            if sobra > 1e-6:
                self._foco[i] = _clamp(self._foco[i] - delta / self._rect[2 + i] * vis[i] / sobra, 0.0, 1.0)
        self._arrasto = (e.x, e.y)
        self._on_slider()

    def _on_slider(self, _v=None):
        self._salvar_config()
        if self._timer_rt:
            try:
                self.root.after_cancel(self._timer_rt)
            except Exception:
                pass
        self._timer_rt = self.root.after(REALTIME_DEBOUNCE_MS, self._rt_tick)

    def _rt_tick(self):
        self._timer_rt = None
        self.atualizar_preview()

    def _on_opcao(self):
        self._salvar_config()
        self.atualizar_preview()

    def reset_basicos(self):
        self.slider_brilho.set(1.0)
        self.slider_contraste.set(1.0)
        self.slider_saturacao.set(1.0)
        self._on_slider()

    def reset_efeitos(self):
        for s, v in (
            (self.slider_temp, 0.0), (self.slider_vinheta, 0.0), (self.slider_grain, 0.0),
            (self.slider_chroma, 0.0), (self.slider_blur, 0.0), (self.slider_hdr, 0.0),
            (self.slider_sombra, 0.0), (self.slider_meios, 0.0), (self.slider_altas, 0.0),
            (self.slider_textura, 0.0), (self.slider_marca_op, 0.5),
        ):
            s.set(v)
        self.var_filtro.set("none")
        self.var_estilo.set("none")
        self.var_rotacao.set(0)
        self.var_esp_h.set(False)
        self.var_esp_v.set(False)
        self.var_marca.set("")
        self._on_slider()

    def preencher_auto(self):
        modo = self.var_mon_modo.get()
        if modo == "span":
            _, _, w, h = virtual_screen_size()
        elif self._monitores and 0 <= self._monitor_sel < len(self._monitores):
            m = self._monitores[self._monitor_sel]
            w, h = m["w"], m["h"]
        else:
            w, h = self._res_primario()
        self.entrada_largura.delete(0, tk.END)
        self.entrada_largura.insert(0, str(w))
        self.entrada_altura.delete(0, tk.END)
        self.entrada_altura.insert(0, str(h))
        self._on_res()

    def selecionar_arquivo(self):
        path = filedialog.askopenfilename(
            title=self.t("dlg_titulo_imagem"),
            filetypes=[(self.t("dlg_tipos_imagem"), "*.png;*.jpg;*.jpeg;*.bmp;*.webp;*.tif;*.tiff")],
        )
        if path:
            self._set_imagem(path)

    def _limpar_cache_origem(self):
        cache = os.path.join(os.getenv("TEMP") or os.getcwd(), "wallpaper_origem_cache.png")
        if os.path.isfile(cache):
            try:
                os.remove(cache)
            except Exception:
                pass

    def _set_imagem(self, path):
        self._zoom, self._foco = 1.0, [0.5, 0.5]
        try:
            with Image.open(path) as im:
                im.verify()
        except Exception:
            messagebox.showerror(self.t("err_titulo"), self.t("err_origem"))
            return
        self._limpar_cache_origem()
        self.caminho_imagem_escolhida = path
        self.lbl_arquivo.config(
            text=self.t("arquivo_prefixo", nome=os.path.basename(path)),
            fg=self.TEMA["texto_principal"],
        )
        self._salvar_config()
        self.atualizar_preview()

    def usar_wallpaper_atual(self):
        self._limpar_cache_origem()
        self.caminho_imagem_escolhida = None
        self.lbl_arquivo.config(text=self.t("fonte_atual"), fg=self.TEMA["texto_secundario"])
        self._salvar_config()
        self.atualizar_preview()

    def _toggle_antes(self, show):
        self._mostrar_antes = show
        self.atualizar_preview()

    def _escolher_cor_luz(self):
        c = colorchooser.askcolor(color=self._luz_cor_hex, title=self.t("luz_cor"))
        if c and c[1]:
            self._luz_cor_hex = c[1]
            self.btn_cor_luz.config(bg=self._luz_cor_hex)
            self._salvar_config()

    def _parse_cor(self):
        h = self._luz_cor_hex.lstrip("#")
        try:
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except Exception:
            return 255, 184, 77

    def _canvas_to_norm(self, x, y):
        ox, oy, pw, ph = self._rect
        return _clamp((x - ox) / pw, 0, 1), _clamp((y - oy) / ph, 0, 1)

    def _luz_proxima(self, x, y, lim=12):
        ox, oy, pw, ph = self._rect
        best, bd = None, lim
        for i, luz in enumerate(self._luzes):
            d = math.hypot(ox + luz["x"] * pw - x, oy + luz["y"] * ph - y)
            if d < bd:
                bd, best = d, i
        return best

    def _luz_click(self, event):
        if self.var_ferramenta.get() != "luz":
            return
        idx = self._luz_proxima(event.x, event.y)
        if idx is not None:
            self._drag_luz_idx = idx
            return
        if len(self._luzes) >= MAX_GLOWS:
            self._set_status(self.t("luz_max"), "erro")
            return
        nx, ny = self._canvas_to_norm(event.x, event.y)
        r, g, b = self._parse_cor()
        self._luzes.append({
            "x": nx, "y": ny, "r": r, "g": g, "b": b,
            "raio": float(self.slider_luz_raio.get()),
            "intensidade": float(self.slider_luz_int.get()),
        })
        self._drag_luz_idx = len(self._luzes) - 1
        self._salvar_config()
        self.atualizar_preview()

    def _luz_drag(self, event):
        if self._drag_luz_idx is None:
            return
        nx, ny = self._canvas_to_norm(event.x, event.y)
        self._luzes[self._drag_luz_idx]["x"] = nx
        self._luzes[self._drag_luz_idx]["y"] = ny
        self._on_slider()

    def _luz_release(self, _event):
        if self._drag_luz_idx is not None:
            self._salvar_config()
        self._drag_luz_idx = None

    def _luz_dbl(self, event):
        if self.var_ferramenta.get() != "luz":
            return
        idx = self._luz_proxima(event.x, event.y, lim=16)
        if idx is not None:
            self._luzes.pop(idx)
            self._salvar_config()
            self.atualizar_preview()

    def _luz_add_centro(self):
        if len(self._luzes) >= MAX_GLOWS:
            self._set_status(self.t("luz_max"), "erro")
            return
        r, g, b = self._parse_cor()
        self._luzes.append({
            "x": 0.5, "y": 0.5, "r": r, "g": g, "b": b,
            "raio": float(self.slider_luz_raio.get()),
            "intensidade": float(self.slider_luz_int.get()),
        })
        self._salvar_config()
        self.atualizar_preview()

    def _luz_limpar(self):
        self._luzes.clear()
        self._salvar_config()
        self.atualizar_preview()

    def verificar_atualizacao(self, silencioso: bool = False):
        def worker():
            try:
                info = buscar_release_github()
                if not info:
                    if not silencioso:
                        self.root.after(
                            0,
                            lambda: messagebox.showinfo(
                                self.t("app_title"),
                                self.t("up_repo"),
                            ),
                        )
                    return

                remota = _parse_versao(info["version"])
                local = _parse_versao(APP_VERSION)
                if remota <= local:
                    if not silencioso:
                        self.root.after(
                            0,
                            lambda: messagebox.showinfo(
                                self.t("app_title"),
                                self.t("up_atual", v=APP_VERSION),
                            ),
                        )
                    return

                def perguntar():
                    confirmar = messagebox.askyesno(
                        self.t("app_title"),
                        self.t("up_nova", n=info["version"], v=APP_VERSION),
                    )
                    if confirmar:
                        self._baixar_e_atualizar(info["url"])

                self.root.after(0, perguntar)
            except Exception as e:
                if not silencioso:
                    self.root.after(
                        0,
                        lambda err=e: messagebox.showwarning(
                            self.t("app_title"),
                            self.t("up_falha", e=err),
                        ),
                    )

        threading.Thread(target=worker, daemon=True).start()

    def _baixar_e_atualizar(self, url: str):
        self._set_status(self.t("up_baixando"))
        self._set_progress(0)

        def worker():
            try:
                def prog(v):
                    self.root.after(0, lambda val=v: self._set_progress(val))

                aplicar_atualizacao_exe(url, on_progress=prog)
                self.root.after(0, self._ao_fechar)
            except Exception as e:
                self.root.after(
                    0,
                    lambda err=e: (
                        self._set_progress(None),
                        self._set_status(self.t("status_erro"), "erro"),
                        messagebox.showerror(self.t("err_titulo"), str(err)),
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _wallpaper_windows(self):
        appdata = os.getenv("APPDATA")
        if not appdata:
            return None
        t = os.path.join(appdata, "Microsoft", "Windows", "Themes", "TranscodedWallpaper")
        if os.path.isfile(t):
            return t
        d = os.path.join(appdata, "Microsoft", "Windows", "Themes", "CachedFiles")
        if os.path.isdir(d):
            files = [a for a in glob.glob(os.path.join(d, "*")) if os.path.isfile(a)]
            if files:
                return max(files, key=os.path.getmtime)
        return None

    def _origem(self):
        if self.caminho_imagem_escolhida and os.path.isfile(self.caminho_imagem_escolhida):
            return self.caminho_imagem_escolhida
        bruto = self._wallpaper_windows()
        if not bruto or not os.path.isfile(bruto):
            return None
        cache = os.path.join(os.getenv("TEMP") or os.getcwd(), "wallpaper_origem_cache.png")
        if not os.path.isfile(cache):
            try:
                with Image.open(bruto) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    im.save(cache, format="PNG")
            except Exception:
                return bruto
        return cache

    def _params(self):
        return {
            "brilho": float(self.slider_brilho.get()),
            "contraste": float(self.slider_contraste.get()),
            "saturacao": float(self.slider_saturacao.get()),
            "modo": self.var_modo.get(),
            "zoom": self._zoom,
            "foco_x": self._foco[0],
            "foco_y": self._foco[1],
            "nitidez": bool(self.var_nitidez.get()),
            "temperatura": float(self.slider_temp.get()),
            "vinheta": float(self.slider_vinheta.get()),
            "grain": float(self.slider_grain.get()),
            "chroma": float(self.slider_chroma.get()),
            "blur_borda": float(self.slider_blur.get()),
            "hdr": float(self.slider_hdr.get()),
            "sombra": float(self.slider_sombra.get()),
            "meios": float(self.slider_meios.get()),
            "altas": float(self.slider_altas.get()),
            "filtro": self.var_filtro.get(),
            "estilo": self.var_estilo.get(),
            "rotacao": int(self.var_rotacao.get()),
            "espelhar_h": bool(self.var_esp_h.get()),
            "espelhar_v": bool(self.var_esp_v.get()),
            "textura": float(self.slider_textura.get()),
            "marca_texto": self.var_marca.get(),
            "marca_op": float(self.slider_marca_op.get()),
            "luzes": list(self._luzes),
        }

    def _processar(self, caminho, largura, altura, p, progress_cb=None, cancel_check=None):
        def prog(v):
            if progress_cb:
                progress_cb(v)
            if cancel_check and cancel_check():
                raise RuntimeError("cancelled")

        prog(5)
        with Image.open(caminho) as im:
            img = ImageOps.exif_transpose(im)
            if img.mode == "P":
                img = img.convert("RGBA")
            if img.mode in ("RGBA", "LA"):
                fundo = Image.new("RGB", img.size, (0, 0, 0))
                fundo.paste(img, mask=img.split()[-1])
                img = fundo
            else:
                img = img.convert("RGB")

            rot = p["rotacao"]
            if rot == 90:
                img = img.transpose(Image.Transpose.ROTATE_90)
            elif rot == 180:
                img = img.transpose(Image.Transpose.ROTATE_180)
            elif rot == 270:
                img = img.transpose(Image.Transpose.ROTATE_270)
            if p["espelhar_h"]:
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if p["espelhar_v"]:
                img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

            prog(15)
            orig_w, orig_h = img.size
            modo = p["modo"]
            if modo == "recortar":
                w0, h0 = img.size
                escala = max(largura / w0, altura / h0) * p["zoom"]
                cw, ch = largura / escala, altura / escala
                x, y = max(0.0, (w0 - cw) * p["foco_x"]), max(0.0, (h0 - ch) * p["foco_y"])
                img = img.resize((largura, altura), Image.Resampling.LANCZOS,
                                 box=(x, y, min(w0, x + cw), min(h0, y + ch)))
            elif modo == "encaixar":
                img = ImageOps.pad(img, (largura, altura), method=Image.Resampling.LANCZOS, color=(0, 0, 0))
            else:
                img = img.resize((largura, altura), Image.Resampling.LANCZOS)

            if p["nitidez"] and (largura > orig_w or altura > orig_h):
                img = img.filter(ImageFilter.UnsharpMask(radius=1.5, percent=120, threshold=3))

            prog(30)
            if abs(p["brilho"] - 1) > 1e-6:
                img = ImageEnhance.Brightness(img).enhance(p["brilho"])
            if abs(p["contraste"] - 1) > 1e-6:
                img = ImageEnhance.Contrast(img).enhance(p["contraste"])
            if abs(p["saturacao"] - 1) > 1e-6:
                img = ImageEnhance.Color(img).enhance(p["saturacao"])

            prog(40)
            img = _aplicar_temperatura(img, p["temperatura"])
            img = _aplicar_curvas(img, p["sombra"], p["meios"], p["altas"])
            img = _aplicar_hdr_ish(img, p["hdr"])
            img = _aplicar_filtro_cor(img, p["filtro"])

            prog(55)
            img = _aplicar_blur_bordas(img, p["blur_borda"])
            img = _aplicar_vinheta(img, p["vinheta"])
            img = _aplicar_chroma(img, p["chroma"])
            img = _aplicar_grain(img, p["grain"])
            if p["textura"] > 0.01:
                img = _aplicar_grain(img, p["textura"] * 0.55)

            prog(75)
            img = _aplicar_estilo(img, p["estilo"])
            img = _aplicar_luzes(img, p["luzes"])
            img = _aplicar_marca(img, p["marca_texto"], p["marca_op"])
            prog(90)
            return img

    def atualizar_preview(self):
        origem = self._origem()
        self.canvas_preview.delete("all")
        cw = int(self.canvas_preview["width"])
        ch = int(self.canvas_preview["height"])
        if not origem or not os.path.isfile(origem):
            self.canvas_preview.create_text(cw // 2, ch // 2, text=self.t("preview_sem"),
                                            fill=self.TEMA["texto_secundario"], font=("Segoe UI", 9))
            return
        res = self._ler_res() or self._res_primario()
        tw, th = res
        scale = min(cw / tw, ch / th, 1.0)
        pw, ph = max(32, int(tw * scale)), max(32, int(th * scale))
        try:
            p = self._params()
            if self._mostrar_antes:
                neutro = dict(p, brilho=1.0, contraste=1.0, saturacao=1.0, nitidez=False, temperatura=0.0,
                              vinheta=0.0, grain=0.0, chroma=0.0, blur_borda=0.0, hdr=0.0, sombra=0.0,
                              meios=0.0, altas=0.0, filtro="none", estilo="none", textura=0.0,
                              marca_texto="", luzes=[])
                img = self._processar(origem, pw, ph, neutro)
            else:
                img = self._processar(origem, pw, ph, p)
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="PPM")
            self._foto_preview_tk = tk.PhotoImage(data=buf.getvalue())
            ox = (cw - pw) // 2
            oy = (ch - ph) // 2
            self._rect = (ox, oy, pw, ph)
            self.canvas_preview.create_image(ox, oy, anchor="nw", image=self._foto_preview_tk)
            if not self._mostrar_antes:
                for luz in self._luzes:
                    lx = ox + luz["x"] * pw
                    ly = oy + luz["y"] * ph
                    self.canvas_preview.create_oval(lx - 5, ly - 5, lx + 5, ly + 5, outline="#fff", width=1)
                    self.canvas_preview.create_oval(
                        lx - 2, ly - 2, lx + 2, ly + 2,
                        fill=f"#{luz['r']:02x}{luz['g']:02x}{luz['b']:02x}",
                    )
        except Exception:
            self.canvas_preview.create_text(cw // 2, ch // 2, text=self.t("preview_erro"),
                                            fill=self.TEMA["texto_secundario"], font=("Segoe UI", 9))

    def cancelar_job(self):
        self._job_cancel = True
        self._set_status(self.t("btn_cancelar"))

    def iniciar_aplicacao(self):
        if self._aplicando:
            return
        res = self._ler_res()
        if not res:
            messagebox.showerror(self.t("err_titulo"), self.t("err_dimensoes", min=MIN_RES, max=MAX_RES))
            return
        origem = self._origem()
        if not origem:
            messagebox.showerror(self.t("err_titulo"), self.t("err_origem"))
            return

        self._job_cancel = False
        self._job_id += 1
        job = self._job_id
        self._aplicando = True
        self.btn_aplicar.config(state="disabled", text=self.t("btn_aplicando"))
        self._set_status(self.t("status_aplicando"))
        self._set_progress(0)

        p = self._params()
        mon_modo = self.var_mon_modo.get()
        monitores = list(self._monitores)
        mon_sel = self._monitor_sel

        def worker():
            err = None
            try:
                def prog(v):
                    if job != self._job_id:
                        raise RuntimeError("cancelled")
                    self.root.after(0, lambda: self._set_progress(v))

                def cancelled():
                    return self._job_cancel or job != self._job_id

                if mon_modo == "span":
                    _, _, vw, vh = virtual_screen_size()
                    alvo_w, alvo_h = vw, vh
                elif mon_modo in ("primary", "per") and monitores:
                    if mon_modo == "primary":
                        m = next((x for x in monitores if x["primary"]), monitores[0])
                    else:
                        m = monitores[mon_sel] if 0 <= mon_sel < len(monitores) else monitores[0]
                    alvo_w, alvo_h = m["w"], m["h"]
                else:
                    alvo_w, alvo_h = res

                img = self._processar(origem, alvo_w, alvo_h, p, prog, cancelled)
                temp = os.path.join(os.getenv("TEMP") or os.getcwd(), "wallpaper_alta_qualidade.png")
                with self._lock:
                    if cancelled():
                        raise RuntimeError("cancelled")
                    img.save(temp, format="PNG", optimize=True)
                    prog(95)
                    try:
                        import winreg
                        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop",
                                            0, winreg.KEY_SET_VALUE) as chave:
                            winreg.SetValueEx(chave, "WallpaperStyle", 0, winreg.REG_SZ,
                                              "22" if mon_modo == "span" else "10")
                            winreg.SetValueEx(chave, "TileWallpaper", 0, winreg.REG_SZ, "0")
                    except (ImportError, OSError):
                        pass
                    ok = ctypes.windll.user32.SystemParametersInfoW(
                        SPI_SETDESKWALLPAPER, 0, temp, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
                    )
                    if not ok:
                        ok = ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, temp, 0)
                    if not ok:
                        err = "SystemParametersInfoW failed"
                prog(100)
            except RuntimeError as e:
                err = "cancelled" if "cancelled" in str(e) else str(e)
            except Exception as e:
                err = str(e)

            def done():
                self._aplicando = False
                try:
                    self.btn_aplicar.config(state="normal", text=self.t("btn_aplicar"))
                except Exception:
                    pass
                self._set_progress(None)
                if err == "cancelled":
                    self._set_status(self.t("status_pronto"))
                elif err:
                    self._set_status(self.t("status_erro"), "erro")
                    messagebox.showerror(self.t("err_inesperado"), self.t("err_processar", erro=err))
                else:
                    self._set_status(self.t("status_ok"), "ok")
                    self._salvar_config()

            self.root.after(0, done)

        threading.Thread(target=worker, daemon=True).start()

    def exportar_imagem(self):
        if self._aplicando:
            return
        res = self._ler_res()
        if not res:
            messagebox.showerror(self.t("err_titulo"), self.t("err_dimensoes", min=MIN_RES, max=MAX_RES))
            return
        origem = self._origem()
        if not origem:
            messagebox.showerror(self.t("err_titulo"), self.t("err_origem"))
            return
        path = filedialog.asksaveasfilename(
            title=self.t("dlg_salvar"),
            defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg;*.jpeg"), ("WebP", "*.webp")],
        )
        if not path:
            return
        self._job_cancel = False
        self._job_id += 1
        job = self._job_id
        self._set_status(self.t("status_aplicando"))
        self._set_progress(0)
        p = self._params()
        w, h = res

        def worker():
            err = None
            try:
                def prog(v):
                    if job != self._job_id:
                        raise RuntimeError("cancelled")
                    self.root.after(0, lambda: self._set_progress(v))

                img = self._processar(origem, w, h, p, prog, lambda: self._job_cancel or job != self._job_id)
                ext = os.path.splitext(path)[1].lower()
                if ext in (".jpg", ".jpeg"):
                    img.convert("RGB").save(path, quality=92, optimize=True)
                elif ext == ".webp":
                    img.save(path, quality=90, method=4)
                else:
                    img.save(path, format="PNG", optimize=True)
            except Exception as e:
                err = str(e)

            def done():
                self._set_progress(None)
                if err and err != "cancelled":
                    self._set_status(self.t("status_erro"), "erro")
                    messagebox.showerror(self.t("err_inesperado"), self.t("err_processar", erro=err))
                elif not err:
                    self._set_status(self.t("status_export_ok"), "ok")
                else:
                    self._set_status(self.t("status_pronto"))

            self.root.after(0, done)

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    if sys.platform != "win32":
        print("Este aplicativo foi feito para Windows.")
        sys.exit(1)
    root = tk.Tk()
    app = WallpaperApp(root)
    root.mainloop()