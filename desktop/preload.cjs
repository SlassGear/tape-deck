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
  choose: (kind, opts = {}) => ipcRenderer.invoke('ace:choose', kind, opts),
  reveal: target => ipcRenderer.invoke('ace:reveal', target),
  openExternal: url => ipcRenderer.invoke('ace:openExternal', url),
  preferences: change => ipcRenderer.invoke('ace:preferences', change),
  onPreferences: listener => {
    const handler = (_event, next) => listener(next);
    ipcRenderer.on('ace:preferencesChanged', handler);
    return () => ipcRenderer.removeListener('ace:preferencesChanged', handler);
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
