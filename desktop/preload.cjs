const { contextBridge, ipcRenderer, webUtils } = require('electron');

contextBridge.exposeInMainWorld('aceStudio', Object.freeze({
  call: async (method, params = {}) => {
    const envelope = await ipcRenderer.invoke('ace:call', method, params);
    if (!envelope || !envelope.ok) {
      const err = new Error(envelope?.error || 'Operation failed');
      err.key = envelope?.key || 'error.operation';
      throw err;
    }
    return envelope.data;
  },
  kit: async (call, method, params, onProgress) => {
    const listen = (_event, id, step) => id === call && onProgress(step);
    ipcRenderer.on('ace:kitProgress', listen);
    try {
      return await ipcRenderer.invoke('ace:kit', call, method, params);
    } finally {
      ipcRenderer.off('ace:kitProgress', listen);
    }
  },
  kitCancel: call => ipcRenderer.send('ace:kitCancel', call),
  /** `get` answers null while this copy cannot look for updates. */
  update: action => ipcRenderer.invoke('ace:update', action),
  onUpdateChanged: listener => {
    const handler = () => listener();
    ipcRenderer.on('ace:updateChanged', handler);
    return () => ipcRenderer.removeListener('ace:updateChanged', handler);
  },
  choose: (kind, opts = {}) => ipcRenderer.invoke('ace:choose', kind, opts),
  reveal: target => ipcRenderer.invoke('ace:reveal', target),
  openExternal: url => ipcRenderer.invoke('ace:openExternal', url),
  preferences: change => ipcRenderer.invoke('ace:preferences', change),
  onPreferences: listener => {
    const handler = (_event, next) => listener(next);
    ipcRenderer.on('ace:preferencesChanged', handler);
    return () => ipcRenderer.removeListener('ace:preferencesChanged', handler);
  },
  onReverseProgress: listener => {
    const handler = (_event, step) => listener(step);
    ipcRenderer.on('ace:reverseProgress', handler);
    return () => ipcRenderer.removeListener('ace:reverseProgress', handler);
  },
  assetUrl: filePath => `music-asset://local/?path=${encodeURIComponent(filePath)}`,
  getDroppedFilePath: file => {
    try {
      if (webUtils && typeof webUtils.getPathForFile === 'function') {
        return webUtils.getPathForFile(file) || '';
      }
      return (file && typeof file.path === 'string') ? file.path : '';
    } catch {
      return '';
    }
  },
}));
