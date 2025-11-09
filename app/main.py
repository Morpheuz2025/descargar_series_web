import os
import json
import logging
from flask import Flask, render_template, request, redirect, jsonify, session
from logic import DescargadorSeries

app = Flask(__name__)
app.secret_key = 'series_downloader_secret_key_2024'
app.config['CONFIG_PATH'] = '/app/data/config.json'

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def load_config():
    if os.path.exists(app.config['CONFIG_PATH']):
        try:
            with open(app.config['CONFIG_PATH'], 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error cargando configuración: {e}")
    
    default_config = {
        "serie_nombre": "The White Lotus",
        "serie_tmdb": "The White Lotus",
        "tmdb_id": None,
        "tmdb_poster": None,
        "episode_group_id": None,
        "episode_group_name": "Default",
        "m3u_url": "http://tv.zeuspro.xyz:8080/get.php?username=Mickael&password=0fbfc1d5b527&type=m3u_plus&output=ts",
        "ruta_descarga": "/volume3/NAS WDFALL/Series WDFALL",
        "api_key_tmdb": "fc1b09dec47a55f24ba6fa42dc1f00b0",
        "usar_tmdb": True,
        "tmdb_lang": "es-MX",
        "destino_alternativo": ""
    }
    save_config(default_config)
    return default_config

def save_config(config):
    os.makedirs(os.path.dirname(app.config['CONFIG_PATH']), exist_ok=True)
    with open(app.config['CONFIG_PATH'], 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4, ensure_ascii=False)

@app.route('/')
def index():
    """Página principal"""
    config = load_config()
    return render_template('index.html', config=config)

@app.route('/settings', methods=['GET', 'POST'])
def settings():
    """Página de configuración"""
    config = load_config()
    
    if request.method == 'POST':
        # Actualizar configuración
        config.update({
            "serie_nombre": request.form.get('serie_nombre', '').strip(),
            "serie_tmdb": request.form.get('serie_tmdb', '').strip(),
            "tmdb_id": request.form.get('tmdb_id') or None,
            "tmdb_poster": request.form.get('tmdb_poster') or None,
            "episode_group_id": request.form.get('episode_group_id') or None,
            "episode_group_name": request.form.get('episode_group_name', 'Default'),
            "m3u_url": request.form.get('m3u_url', '').strip(),
            "ruta_descarga": request.form.get('ruta_descarga', '').strip(),
            "api_key_tmdb": request.form.get('api_key_tmdb', '').strip(),
            "tmdb_lang": request.form.get('tmdb_lang', 'es-MX').strip(),
            "destino_alternativo": request.form.get('destino_alternativo', '').strip(),
            "usar_tmdb": request.form.get('usar_tmdb') == 'on'
        })
        
        save_config(config)
        return redirect('/settings?saved=1')
    
    return render_template('settings.html', config=config)

@app.route('/api/search-series', methods=['POST'])
def api_search_series():
    """Buscar series en TMDB"""
    try:
        data = request.get_json()
        query = data.get('query', '').strip()
        
        if not query:
            return jsonify({'status': 'error', 'message': 'Query vacío'}), 400
        
        config = load_config()
        descargador = DescargadorSeries(config)
        results = descargador.search_tmdb_series(query)
        
        return jsonify({
            'status': 'success',
            'results': results
        })
        
    except Exception as e:
        logger.error(f"Error buscando series: {e}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

@app.route('/api/get-episode-groups', methods=['POST'])
def api_get_episode_groups():
    """Obtener grupos de episodios alternativos"""
    try:
        data = request.get_json()
        series_id = data.get('series_id')
        
        if not series_id:
            return jsonify({'status': 'error', 'message': 'ID de serie requerido'}), 400
        
        config = load_config()
        descargador = DescargadorSeries(config)
        groups = descargador.get_episode_groups(series_id)
        
        return jsonify({
            'status': 'success',
            'groups': groups
        })
        
    except Exception as e:
        logger.error(f"Error obteniendo grupos: {e}")
        return jsonify({
            'status': 'error',
            'message': str(e)
        }), 500

@app.route('/api/status')
def api_status():
    """API para obtener estado actual"""
    return jsonify({
        'status': 'ready',
        'session_data': dict(session)
    })

@app.route('/api/start-download', methods=['POST'])
def api_start_download():
    """Iniciar proceso de descarga - MANTIENE LA LÓGICA ROBUSTA DE V1"""
    try:
        config = load_config()
        descargador = DescargadorSeries(config)
        
        # Iniciar en segundo plano
        session['download_status'] = 'running'
        session['progress'] = 0
        session['current_file'] = ''
        session['message'] = 'Iniciando descarga...'
        
        # Ejecutar la descarga (esto se puede mejorar con threads)
        # MANTIENE LA LÓGICA ORIGINAL QUE FUNCIONABA BIEN
        resultado = descargador.ejecutar_descarga()
        
        session['download_status'] = 'completed'
        session['progress'] = 100
        session['message'] = 'Descarga completada'
        
        return jsonify({
            'status': 'completed', 
            'message': 'Descarga finalizada correctamente',
            'resultado': resultado
        })
        
    except Exception as e:
        logger.error(f"Error iniciando descarga: {e}")
        session['download_status'] = 'error'
        session['message'] = f'Error: {str(e)}'
        return jsonify({
            'status': 'error', 
            'message': str(e)
        }), 500

@app.route('/api/download-progress')
def api_download_progress():
    """API para obtener progreso de descarga"""
    return jsonify({
        'status': session.get('download_status', 'idle'),
        'progress': session.get('progress', 0),
        'current_file': session.get('current_file', ''),
        'message': session.get('message', '')
    })

@app.route('/api/test-connection')
def api_test_connection():
    """API para probar conexión"""
    try:
        config = load_config()
        descargador = DescargadorSeries(config)
        
        # Probar conexión M3U
        entries = descargador.fetch_m3u_entries()
        
        return jsonify({
            'status': 'success',
            'message': f'Conexión exitosa. Encontradas {len(entries)} entradas en M3U',
            'entries_count': len(entries)
        })
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'message': f'Error de conexión: {str(e)}'
        }), 500

if __name__ == '__main__':
    # Crear directorios necesarios
    os.makedirs('/app/data', exist_ok=True)
    os.makedirs('/app/logs', exist_ok=True)
    
    # Cargar configuración inicial
    load_config()
    
    logger.info("🚀 Iniciando Series Downloader en puerto 6010")
    app.run(host='0.0.0.0', port=6010, debug=False)