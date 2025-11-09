import re
import json
import subprocess
from pathlib import Path
import requests
from time import sleep
import logging

logger = logging.getLogger(__name__)

class DescargadorSeries:
    def __init__(self, config):
        self.config = config
        self.setup_paths()
        
    def setup_paths(self):
        """Configurar rutas base"""
        self.base_path = Path(self.config['ruta_descarga'])
        self.serie_folder = Path(self.config['serie_nombre'])
        self.dest_path = self.base_path / self.serie_folder
        self.log_dir = Path("/app/logs")
        self.tmdb_cache_file = Path("/app/data/tmdb_cache.json")
        
        # Crear directorios necesarios
        self.log_dir.mkdir(exist_ok=True)
        for log_file in ["descargados.log", "omitidos.log", "errores.log"]:
            (self.log_dir / log_file).touch(exist_ok=True)
            
        if not self.tmdb_cache_file.exists():
            self.tmdb_cache_file.write_text(json.dumps({}, ensure_ascii=False))
    
    def load_tmdb_cache(self):
        """Cargar caché de TMDB"""
        try:
            return json.loads(self.tmdb_cache_file.read_text(encoding="utf-8"))
        except:
            return {}
    
    def save_tmdb_cache(self, cache):
        """Guardar caché de TMDB"""
        try:
            self.tmdb_cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error(f"Error guardando caché: {e}")
    
    def clean_filename(self, s):
        """Limpiar nombre de archivo"""
        s = re.sub(r'[\/:*?"<>|]', '_', s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s
    
    def fetch_m3u_entries(self):
        """Obtener entradas M3U"""
        entries = []
        try:
            logger.info(f"Descargando M3U desde: {self.config['m3u_url']}")
            with requests.get(self.config['m3u_url'], stream=True, timeout=180) as r:
                r.raise_for_status()
                info_line = None
                for raw_line in r.iter_lines():
                    if raw_line is None:
                        continue
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    if line.startswith("#EXTINF:"):
                        info_line = line
                    elif line.lower().startswith("http") and info_line:
                        stream_url = line
                        m_tvg = re.search(r'tvg-name="([^"]+)"', info_line, flags=re.I)
                        tvg_name = m_tvg.group(1).strip() if m_tvg else re.split(",", info_line, 1)[-1].strip()
                        entries.append((tvg_name, stream_url, info_line))
                        info_line = None
            logger.info(f"Encontradas {len(entries)} entradas en M3U")
        except Exception as e:
            logger.error(f"Error leyendo M3U: {e}")
        return entries
    
    def detect_season_episode(self, title):
        """Detectar temporada y episodio"""
        patterns = [
            r'[Ss]\s?(\d{1,2})\s?[Ee]\s?(\d{1,3})',
            r'(\d{1,2})\s?[xX]\s?(\d{1,3})',
            r'[Ss](\d{1,2})[Ee](\d{1,3})'
        ]
        
        for pattern in patterns:
            m = re.search(pattern, title)
            if m:
                groups = m.groups()
                if len(groups) == 2:
                    return int(groups[0]), int(groups[1])
        return None, None
    
    def existing_episode_present(self, season, episode):
        """Verificar si el episodio ya existe"""
        if season is None:
            return False
            
        season_dir = self.dest_path / f"Season {season}"
        if not season_dir.exists():
            return False
            
        patterns = [
            rf'[sS]\s?0*{season}\s?[eE]\s?0*{episode}\b',
            rf'[sS]0*{season}[eE]0*{episode}\b',
            rf'S{season:02d}E{episode:02d}'
        ]
        
        for p in season_dir.rglob('*'):
            if not p.is_file():
                continue
            name = p.name
            if any(re.search(pattern, name, re.I) for pattern in patterns):
                return True
        return False
    
    def search_tmdb_series(self, query):
        """Buscar series en TMDB y devolver múltiples resultados"""
        if not self.config.get('api_key_tmdb'):
            return []
            
        try:
            params = {
                "api_key": self.config['api_key_tmdb'],
                "query": query,
                "language": self.config.get('tmdb_lang', 'es-MX'),
                "page": 1
                "include_adult": "true"
            }
            
            response = requests.get(
                "https://api.themoviedb.org/3/search/tv",
                params=params,
                timeout=15
            )
            
            if response.status_code == 200:
                data = response.json()
                results = []
                for item in data.get("results", [])[:10]:  # Limitar a 10 resultados
                    results.append({
                        "id": item["id"],
                        "name": item.get("name", "N/A"),
                        "original_name": item.get("original_name", ""),
                        "first_air_date": item.get("first_air_date", ""),
                        "overview": item.get("overview", ""),
                        "poster_path": item.get("poster_path", "")
                    })
                return results
            else:
                logger.error(f"Error TMDB API: {response.status_code}")
                return []
                
        except Exception as e:
            logger.error(f"Error buscando en TMDB: {e}")
            return []
    
    def get_episode_groups(self, series_id):
        """Obtener grupos de episodios alternativos disponibles"""
        if not self.config.get('api_key_tmdb'):
            return []
            
        try:
            params = {
                "api_key": self.config['api_key_tmdb']
            }
            
            response = requests.get(
                f"https://api.themoviedb.org/3/tv/{series_id}/episode_groups",
                params=params,
                timeout=15
            )
            
            if response.status_code == 200:
                data = response.json()
                groups = []
                for group in data.get("results", []):
                    groups.append({
                        "id": group["id"],
                        "name": group.get("name", "Unknown"),
                        "type": group.get("type", 0),
                        "description": group.get("description", "")
                    })
                return groups
            return []
                
        except Exception as e:
            logger.error(f"Error obteniendo grupos: {e}")
            return []
    
    def get_episode_title_tmdb(self, tmdb_cache, series_id, season, episode, episode_group_id=None):
        """Obtener título del episodio desde TMDB con soporte para órdenes alternativos"""
        if not series_id or not self.config.get('usar_tmdb'):
            return None
        
        # Clave de caché incluye el grupo si existe
        cache_key = f"{series_id}-{season}-{episode}"
        if episode_group_id:
            cache_key = f"{series_id}-{episode_group_id}-{season}-{episode}"
            
        if cache_key in tmdb_cache:
            return tmdb_cache[cache_key]
            
        try:
            # Si hay un grupo alternativo, usarlo
            if episode_group_id:
                ep_url = f"https://api.themoviedb.org/3/tv/episode_group/{episode_group_id}"
            else:
                ep_url = f"https://api.themoviedb.org/3/tv/{series_id}/season/{season}/episode/{episode}"
            
            params = {
                "api_key": self.config['api_key_tmdb'],
                "language": self.config.get('tmdb_lang', 'es-MX')
            }
            
            response = requests.get(ep_url, params=params, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                
                # Si es un grupo alternativo, buscar el episodio específico
                if episode_group_id:
                    for group in data.get("groups", []):
                        if group.get("order") == season - 1:  # Los grupos empiezan en 0
                            for ep in group.get("episodes", []):
                                if ep.get("order") == episode - 1:
                                    title = ep.get("name")
                                    if title:
                                        tmdb_cache[cache_key] = title
                                        self.save_tmdb_cache(tmdb_cache)
                                        return title
                else:
                    title = data.get("name")
                    if title:
                        tmdb_cache[cache_key] = title
                        self.save_tmdb_cache(tmdb_cache)
                        logger.info(f"✅ Título obtenido: {title}")
                        
                sleep(0.25)  # Rate limiting
                return title
            else:
                logger.warning(f"Episodio no encontrado en TMDB: S{season}E{episode}")
                return None
                
        except Exception as e:
            logger.error(f"Error obteniendo título TMDB: {e}")
            return None
    
    def download_with_wget(self, stream_url, destino):
        """Descargar usando wget"""
        tmp = destino.with_suffix(destino.suffix + ".part")
        cmd = ["wget", "-c", "--tries=3", "--timeout=30", "-O", str(tmp), stream_url]
        
        try:
            logger.info(f"Descargando: {stream_url}")
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and tmp.exists():
                tmp.rename(destino)
                logger.info(f"✅ Descarga completada: {destino}")
                return True
            else:
                logger.error(f"❌ Wget error: {result.stderr}")
                if tmp.exists():
                    tmp.unlink()
                return False
        except Exception as e:
            logger.error(f"❌ Error en descarga: {e}")
            if tmp.exists():
                tmp.unlink()
            return False
    
    def ejecutar_descarga(self):
        """Ejecutar proceso completo de descarga"""
        logger.info("🎬 Iniciando proceso de descarga...")
        
        if not self.dest_path.exists():
            return f"❌ ERROR: No existe la carpeta destino: {self.dest_path}"
        
        tmdb_cache = self.load_tmdb_cache()
        entries = self.fetch_m3u_entries()
        
        if not entries:
            return "❌ ERROR: No se pudieron obtener entradas del M3U"
        
        logger.info(f"📥 Procesando {len(entries)} entradas...")
        
        # Obtener ID y grupo de episodios
        series_id = self.config.get('tmdb_id')
        episode_group_id = self.config.get('episode_group_id')
        
        descargados = 0
        omitidos = 0
        errores = 0
        
        for tvg_name, stream_url, _ in entries:
            # Filtrar por nombre de serie
            serie_names = [
                self.config['serie_nombre'].lower(),
                self.config['serie_tmdb'].lower(),
                self.serie_folder.name.lower()
            ]
            
            if not any(name in tvg_name.lower() for name in serie_names if name):
                continue
            
            season, episode = self.detect_season_episode(tvg_name)
            if season is None or episode is None:
                with open(self.log_dir / "errores.log", "a", encoding="utf-8") as f:
                    f.write(f"Sin coincidencia: {tvg_name}\n")
                continue
            
            if self.existing_episode_present(season, episode):
                omitidos += 1
                logger.info(f"⏭️  Ya existe: S{season:02d}E{episode:02d}")
                with open(self.log_dir / "omitidos.log", "a", encoding="utf-8") as f:
                    f.write(f"Ya existe: {self.serie_folder} S{season:02d}E{episode:02d}\n")
                continue
            
            # Obtener título
            title = None
            if series_id:
                title = self.get_episode_title_tmdb(tmdb_cache, series_id, season, episode, episode_group_id)
            
            if not title:
                # Fallback: extraer título del nombre del stream
                after = re.split(r'[Ss]\s?\d{1,2}\s?[Ee]\s?\d{1,3}', tvg_name, flags=re.I)
                title = after[1].strip(" -,") if len(after) > 1 else f"Episodio {episode}"
            
            # Preparar destino
            season_dir = self.dest_path / f"Season {season}"
            season_dir.mkdir(parents=True, exist_ok=True)
            filename = f"{self.serie_folder} - S{season:02d}E{episode:02d} - {self.clean_filename(title)}.mkv"
            destino = season_dir / filename
            
            if destino.exists():
                omitidos += 1
                continue
            
            # Descargar
            logger.info(f"📥 Descargando: S{season:02d}E{episode:02d} - {title}")
            success = self.download_with_wget(stream_url, destino)
            
            if success:
                descargados += 1
                with open(self.log_dir / "descargados.log", "a", encoding="utf-8") as f:
                    f.write(f"{tvg_name} -> {destino}\n")
            else:
                errores += 1
                with open(self.log_dir / "errores.log", "a", encoding="utf-8") as f:
                    f.write(f"FALLÓ: {tvg_name} -> {destino}\n")
        
        self.save_tmdb_cache(tmdb_cache)
        
        resultado = f"""
📊 RESUMEN DE DESCARGA:
✅ Descargados: {descargados}
⏭️  Omitidos: {omitidos}
❌ Errores: {errores}
🎯 Serie: {self.config['serie_nombre']}
📁 Destino: {self.dest_path}
{'🔍 TMDB: ✅ Conectado' if series_id else '🔍 TMDB: ❌ No disponible'}
"""
        
        logger.info("✅ Proceso de descarga completado")
        return resultado
