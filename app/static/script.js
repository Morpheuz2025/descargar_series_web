// Configuración global
const CONFIG = {
    apiBase: '',
    pollInterval: 2000,
    maxLogLines: 1000
};

// Estado de la aplicación
let appState = {
    isDownloading: false,
    currentProgress: 0,
    currentFile: '',
    downloadStatus: 'idle',
    logs: []
};

// Elementos DOM
const elements = {
    startDownload: document.getElementById('start-download'),
    progressSection: document.getElementById('progress-section'),
    progressFill: document.getElementById('progress-fill'),
    progressPercent: document.getElementById('progress-percent'),
    currentFile: document.getElementById('current-file'),
    downloadStatus: document.getElementById('download-status'),
    logsContent: document.getElementById('logs-content'),
    clearLogs: document.getElementById('clear-logs'),
    confirmModal: document.getElementById('confirm-modal'),
    confirmStart: document.getElementById('confirm-start'),
    confirmCancel: document.getElementById('confirm-cancel')
};

// Utilidades
const utils = {
    formatBytes(bytes) {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    },

    formatTime(seconds) {
        const h = Math.floor(seconds / 3600);
        const m = Math.floor((seconds % 3600) / 60);
        const s = Math.floor(seconds % 60);
        return [h, m, s].map(v => v.toString().padStart(2, '0')).join(':');
    },

    escapeHtml(unsafe) {
        return unsafe
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    },

    addLog(message, type = 'info') {
        const timestamp = new Date().toLocaleTimeString();
        const icon = this.getLogIcon(type);
        const logEntry = `[${timestamp}] ${icon} ${message}`;
        
        appState.logs.push(logEntry);
        
        // Mantener máximo de líneas
        if (appState.logs.length > CONFIG.maxLogLines) {
            appState.logs = appState.logs.slice(-CONFIG.maxLogLines);
        }
        
        this.updateLogsDisplay();
    },

    getLogIcon(type) {
        const icons = {
            info: '🔵',
            success: '✅',
            warning: '⚠️',
            error: '❌',
            download: '📥',
            system: '⚙️'
        };
        return icons[type] || icons.info;
    },

    updateLogsDisplay() {
        if (elements.logsContent) {
            elements.logsContent.textContent = appState.logs.join('\n');
            elements.logsContent.scrollTop = elements.logsContent.scrollHeight;
        }
    },

    updateProgress(progress, file = '', status = '') {
        appState.currentProgress = progress;
        appState.currentFile = file;
        appState.downloadStatus = status;

        if (elements.progressFill) {
            elements.progressFill.style.width = `${progress}%`;
        }

        if (elements.progressPercent) {
            elements.progressPercent.textContent = `${progress}%`;
        }

        if (elements.currentFile) {
            elements.currentFile.textContent = file || 'Preparando descarga...';
        }

        if (elements.downloadStatus) {
            elements.downloadStatus.textContent = status || this.getStatusText(progress);
        }
    },

    getStatusText(progress) {
        if (progress === 0) return 'Esperando...';
        if (progress < 25) return 'Iniciando descarga...';
        if (progress < 50) return 'Descargando...';
        if (progress < 75) return 'Procesando...';
        if (progress < 100) return 'Finalizando...';
        return 'Completado';
    },

    showNotification(message, type = 'info') {
        // Crear notificación toast
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.innerHTML = `
            <div class="toast-content">
                <span class="toast-icon">${this.getLogIcon(type)}</span>
                <span class="toast-message">${message}</span>
            </div>
        `;

        // Estilos para el toast
        toast.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 0.5rem;
            padding: 1rem;
            box-shadow: 0 4px 6px var(--shadow);
            z-index: 10000;
            transform: translateX(400px);
            transition: transform 0.3s ease;
            max-width: 400px;
        `;

        document.body.appendChild(toast);

        // Animación de entrada
        setTimeout(() => {
            toast.style.transform = 'translateX(0)';
        }, 100);

        // Auto-remover después de 5 segundos
        setTimeout(() => {
            toast.style.transform = 'translateX(400px)';
            setTimeout(() => {
                if (toast.parentNode) {
                    toast.parentNode.removeChild(toast);
                }
            }, 300);
        }, 5000);
    }
};

// API Functions
const api = {
    async startDownload() {
        try {
            const response = await fetch('/api/start-download', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                }
            });

            const data = await response.json();
            
            if (response.ok) {
                utils.addLog('Descarga iniciada correctamente', 'success');
                utils.showNotification('Descarga iniciada', 'success');
                return data;
            } else {
                throw new Error(data.message || 'Error al iniciar descarga');
            }
        } catch (error) {
            console.error('Error starting download:', error);
            utils.addLog(`Error al iniciar descarga: ${error.message}`, 'error');
            utils.showNotification('Error al iniciar descarga', 'error');
            throw error;
        }
    },

    async getDownloadProgress() {
        try {
            const response = await fetch('/api/download-progress');
            const data = await response.json();
            
            if (response.ok) {
                return data;
            } else {
                throw new Error('Error obteniendo progreso');
            }
        } catch (error) {
            console.error('Error getting progress:', error);
            throw error;
        }
    },

    async getSystemStatus() {
        try {
            const response = await fetch('/api/status');
            return await response.json();
        } catch (error) {
            console.error('Error getting status:', error);
            return { status: 'error' };
        }
    }
};

// Polling para progreso de descarga
let progressInterval = null;

function startProgressPolling() {
    if (progressInterval) {
        clearInterval(progressInterval);
    }

    progressInterval = setInterval(async () => {
        try {
            const progressData = await api.getDownloadProgress();
            
            utils.updateProgress(
                progressData.progress || 0,
                progressData.current_file || '',
                progressData.message || ''
            );

            // Actualizar estado de la aplicación
            appState.isDownloading = progressData.status === 'running';
            appState.downloadStatus = progressData.status;

            // Si la descarga terminó, detener el polling
            if (progressData.status === 'completed' || progressData.status === 'error') {
                stopProgressPolling();
                
                if (progressData.status === 'completed') {
                    utils.addLog('Descarga completada exitosamente', 'success');
                    utils.showNotification('Descarga completada', 'success');
                } else {
                    utils.addLog('Error en la descarga', 'error');
                    utils.showNotification('Error en la descarga', 'error');
                }

                // Restablecer botón después de un delay
                setTimeout(() => {
                    if (elements.startDownload) {
                        elements.startDownload.disabled = false;
                        elements.startDownload.innerHTML = '<span class="btn-icon">🚀</span> Iniciar Descarga';
                    }
                    utils.updateProgress(0, '', 'Listo para nueva descarga');
                }, 2000);
            }

        } catch (error) {
            console.error('Error en polling:', error);
        }
    }, CONFIG.pollInterval);
}

function stopProgressPolling() {
    if (progressInterval) {
        clearInterval(progressInterval);
        progressInterval = null;
    }
}

// Event Handlers
function initializeEventHandlers() {
    // Botón de iniciar descarga
    if (elements.startDownload) {
        elements.startDownload.addEventListener('click', () => {
            elements.confirmModal.classList.add('show');
        });
    }

    // Confirmar inicio de descarga
    if (elements.confirmStart) {
        elements.confirmStart.addEventListener('click', async () => {
            elements.confirmModal.classList.remove('show');
            
            try {
                // Deshabilitar botón y mostrar estado de carga
                elements.startDownload.disabled = true;
                elements.startDownload.innerHTML = '<span class="btn-icon">⏳</span> Iniciando...';
                
                // Mostrar sección de progreso
                if (elements.progressSection) {
                    elements.progressSection.style.display = 'block';
                }

                utils.addLog('Solicitando inicio de descarga...', 'info');
                utils.updateProgress(0, 'Inicializando...', 'Conectando...');

                // Iniciar descarga
                await api.startDownload();
                
                // Iniciar polling de progreso
                startProgressPolling();
                
            } catch (error) {
                // Re-habilitar botón en caso de error
                elements.startDownload.disabled = false;
                elements.startDownload.innerHTML = '<span class="btn-icon">🚀</span> Iniciar Descarga';
                
                // Ocultar progreso
                if (elements.progressSection) {
                    elements.progressSection.style.display = 'none';
                }
            }
        });
    }

    // Cancelar confirmación
    if (elements.confirmCancel) {
        elements.confirmCancel.addEventListener('click', () => {
            elements.confirmModal.classList.remove('show');
        });
    }

    // Limpiar logs
    if (elements.clearLogs) {
        elements.clearLogs.addEventListener('click', () => {
            appState.logs = [];
            utils.updateLogsDisplay();
            utils.addLog('Logs limpiados', 'system');
        });
    }

    // Cerrar modal al hacer click fuera
    if (elements.confirmModal) {
        elements.confirmModal.addEventListener('click', (e) => {
            if (e.target === elements.confirmModal) {
                elements.confirmModal.classList.remove('show');
            }
        });
    }

    // Tecla Escape para cerrar modal
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && elements.confirmModal.classList.contains('show')) {
            elements.confirmModal.classList.remove('show');
        }
    });
}

// Inicialización de la aplicación
function initializeApp() {
    console.log('🚀 Inicializando Series Downloader...');
    
    // Inicializar manejadores de eventos
    initializeEventHandlers();
    
    // Verificar estado del sistema
    api.getSystemStatus().then(status => {
        utils.addLog(`Sistema inicializado. Estado: ${status.status}`, 'system');
    });

    // Agregar estilos para toast notifications
    const toastStyles = `
        .toast-content {
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        
        .toast-icon {
            font-size: 1.25rem;
        }
        
        .toast-message {
            font-weight: 500;
        }
        
        .toast-success {
            border-left: 4px solid var(--success);
        }
        
        .toast-error {
            border-left: 4px solid var(--error);
        }
        
        .toast-warning {
            border-left: 4px solid var(--warning);
        }
        
        .toast-info {
            border-left: 4px solid var(--primary);
        }
    `;
    
    const styleSheet = document.createElement('style');
    styleSheet.textContent = toastStyles;
    document.head.appendChild(styleSheet);

    // Log inicial
    utils.addLog('Aplicación web cargada correctamente', 'success');
    utils.addLog('Interfaz lista para usar', 'info');
}

// Inicializar cuando el DOM esté listo
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initializeApp);
} else {
    initializeApp();
}

// Exportar para uso global (debug)
window.SeriesDownloader = {
    appState,
    utils,
    api,
    config: CONFIG
};