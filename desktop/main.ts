import {spawn} from 'node:child_process';
import {app, BrowserWindow, dialog, ipcMain} from 'electron';
import {existsSync} from 'node:fs';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {openRouterConfig, scoreWithOpenRouter} from './openrouter';
import {cleanRubric} from './workflow';
import type {Contact, Pick, Result, Snapshot} from './contract';

const envPath = join(app.getAppPath(), '.env');
if (existsSync(envPath)) process.loadEnvFile(envPath);

const {model, enabled} = openRouterConfig();
const sampleCsv = () => join(app.getAppPath(), 'sample-leads.csv');
const dbPath = () => join(app.getPath('userData'), 'leads.sqlite');
let db: DatabaseSync;
let window: BrowserWindow;
let busy = false;

function openDatabase() {
  const database = new DatabaseSync(dbPath());
  database.exec(`CREATE TABLE IF NOT EXISTS dataset (label TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS contacts (id INTEGER PRIMARY KEY, name TEXT NOT NULL, company TEXT NOT NULL,
      role TEXT NOT NULL, score INTEGER CHECK(score BETWEEN 0 AND 100), reason TEXT, rubric TEXT, model TEXT);`);
  return database;
}

function importWithPython(csvPath: string) {
  db.close();
  return new Promise<void>((resolve, reject) => {
    let settled = false;
    const finish = (error?: Error) => {
      if (settled) return;
      settled = true;
      try { db = openDatabase(); }
      catch (openError) { reject(openError instanceof Error ? openError : new Error('Import failed')); return; }
      if (error) reject(error);
      else resolve();
    };
    const child = spawn('python3', [join(app.getAppPath(), 'import_csv.py'), dbPath(), csvPath], {stdio: ['ignore', 'ignore', 'ignore']});
    child.on('error', error => finish(error));
    child.on('close', code => finish(code === 0 ? undefined : new Error('Import failed')));
  });
}

function transaction(action: () => void) {
  db.exec('BEGIN');
  try { action(); db.exec('COMMIT'); }
  catch (error) { db.exec('ROLLBACK'); throw error; }
}

function status(): Snapshot {
  const {total, evaluated} = db.prepare('SELECT count(*) AS total, count(score) AS evaluated FROM contacts').get() as {total: number; evaluated: number};
  const label = String(db.prepare('SELECT label FROM dataset').get()?.label ?? '');
  const picks = db.prepare('SELECT name, company, role, score, reason FROM contacts WHERE score IS NOT NULL ORDER BY score DESC, id').all() as unknown as Pick[];
  return {total, evaluated, label, picks, model, enabled};
}

function handle(channel: string, action: (input: unknown) => Promise<void>, failure: string) {
  ipcMain.handle(channel, async (event, input): Promise<Result> => {
    if (event.senderFrame !== window.webContents.mainFrame) return {error: 'Invalid window.'};
    if (busy) return {error: 'Another operation is in progress.'};
    busy = true;
    try { await action(input); return {state: status()}; }
    catch (error) {
      if (error instanceof Error && /^(OpenRouter |Invalid )/.test(error.message)) return {error: error.message};
      return {error: failure};
    } finally { busy = false; }
  });
}

if (!app.requestSingleInstanceLock()) app.quit();
else void app.whenReady().then(async () => {
  db = openDatabase();
  const {total} = db.prepare('SELECT count(*) AS total FROM contacts').get() as {total: number};
  if (!total) await importWithPython(sampleCsv());
  handle('status', async () => {}, 'Could not read local progress.');
  handle('evaluate', async input => {
    const rubric = cleanRubric(input);
    if (!enabled) throw new Error();
    const batch = db.prepare('SELECT id, company, role FROM contacts WHERE score IS NULL ORDER BY id LIMIT 10').all() as unknown as (Contact & {id: number})[];
    if (!batch.length) throw new Error();
    const prospects = batch.map(row => ({id: row.id, company: row.company, position: row.role}));
    const outcome = await scoreWithOpenRouter({rubric, prospects});
    transaction(() => {
      const update = db.prepare('UPDATE contacts SET score = ?, reason = ?, rubric = ?, model = ? WHERE id = ?');
      for (const {score, reason, id} of outcome.scores) update.run(score, reason, rubric, model, id);
    });
  }, 'Batch not saved. Check your network, model settings, and rubric (no emails or links).');
  window = new BrowserWindow({width: 1000, height: 760, webPreferences: {
    preload: join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, nodeIntegration: false,
  }});
  window.webContents.setWindowOpenHandler(() => ({action: 'deny'}));
  window.webContents.on('will-navigate', event => event.preventDefault());
  return window.loadFile(join(__dirname, '../ui/index.html'));
}).catch(() => { dialog.showErrorBox('Lead generator', 'Could not open the app, the sample leads, or the local database.'); app.quit(); });
app.on('window-all-closed', () => app.quit());
