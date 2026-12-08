import {contextBridge, ipcRenderer} from 'electron';
import type {Desktop} from './contract';

const api: Desktop = {
  status: () => ipcRenderer.invoke('status'),
  evaluate: rubric => ipcRenderer.invoke('evaluate', rubric),
};
contextBridge.exposeInMainWorld('leads', api);
