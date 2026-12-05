import {contextBridge, ipcRenderer} from 'electron';
import type {Desktop} from './contract';

const api: Desktop = {
  status: () => ipcRenderer.invoke('status'),
  importCsv: () => ipcRenderer.invoke('import-csv'),
  evaluate: thesis => ipcRenderer.invoke('evaluate', thesis),
};
contextBridge.exposeInMainWorld('prospects', api);
