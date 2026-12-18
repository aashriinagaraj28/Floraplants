import React, { useEffect, useState } from 'react';
import {
  Bell,
  BookOpen,
  CalendarCheck2,
  Clock,
  Droplets,
  FlaskConical,
  Plus,
  Trash2,
} from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, Card, EmptyState, LoadingState, Surface } from '../components/UI';
import { NavSection } from '../components/Layout';

type CareTab = 'reminders' | 'soil' | 'journal' | 'medicinal-scan';

export const PlantCarePage: React.FC<{ onNavigate: (s: NavSection) => void }> = ({ onNavigate }) => {
  const [tab, setTab] = useState<CareTab>('reminders');
  const [plants, setPlants] = useState<any[]>([]);
  const [selectedPlantId, setSelectedPlantId] = useState<number | ''>('');
  const [loading, setLoading] = useState(true);

  // Reminders state
  const [reminders, setReminders] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [rType, setRType] = useState('watering');
  const [rTitle, setRTitle] = useState('');
  const [rDue, setRDue] = useState(() => new Date().toISOString().slice(0, 10));
  const [rInterval, setRInterval] = useState('7');
  const [rNotes, setRNotes] = useState('');
  const [remNotice, setRemNotice] = useState('');

  // Soil analysis state
  const [soilFile, setSoilFile] = useState<File | null>(null);
  const [sensorConnected, setSensorConnected] = useState(false);
  const [sensorReading, setSensorReading] = useState('');
  const [sensorLabel, setSensorLabel] = useState('');
  const [soilResult, setSoilResult] = useState<any>(null);
  const [soilHistory, setSoilHistory] = useState<any[]>([]);
  const [soilError, setSoilError] = useState('');
  const [soilLoading, setSoilLoading] = useState(false);

  // Journal state
  const [journalEntries, setJournalEntries] = useState<any[]>([]);
  const [jTitle, setJTitle] = useState('');
  const [jNotes, setJNotes] = useState('');
  const [jDate, setJDate] = useState('');
  const [jActivity, setJActivity] = useState('');
  const [jPhoto, setJPhoto] = useState<File | null>(null);
  const [jError, setJError] = useState('');

  // Direct medicinal image scan state
  const [medFile, setMedFile] = useState<File | null>(null);
  const [medResult, setMedResult] = useState<any>(null);
  const [medError, setMedError] = useState('');
  const [medLoading, setMedLoading] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [pRes, remRes, jRes] = await Promise.all([
        api.get<{ plants: any[] }>('/api/plants'),
        api.get<{ reminders: any[]; history: any[] }>('/api/reminders'),
        api.get<{ entries: any[] }>('/api/journal'),
      ]);
      setPlants(pRes.plants);
      setReminders(remRes.reminders);
      setHistory(remRes.history);
      setJournalEntries(jRes.entries);
      if (pRes.plants.length > 0 && !selectedPlantId) {
        setSelectedPlantId(pRes.plants[0].saved_plant_id);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedPlantId) {
      setSoilHistory([]);
      return;
    }
    api
      .get<{ soil_analyses: any[] }>(`/api/plants/${selectedPlantId}/soil`)
      .then((r) => setSoilHistory(r.soil_analyses))
      .catch(() => {});
  }, [selectedPlantId]);

  const requestBrowserNotifications = async () => {
    if (!('Notification' in window)) {
      setRemNotice('Browser notifications are not supported on this device.');
      return;
    }
    const perm = await Notification.requestPermission();
    setRemNotice(
      perm === 'granted'
        ? 'Care reminder notifications enabled.'
        : 'Notification permission was not granted.'
    );
  };

  const handleCreateReminder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlantId || !rTitle) return;
    setRemNotice('');
    try {
      const res = await api.post<any>('/api/reminders', {
        saved_plant_id: Number(selectedPlantId),
        task_type: rType,
        title: rTitle,
        due_at: rDue,
        interval_days: rInterval ? Number(rInterval) : null,
        notes: rNotes,
      });
      setRTitle('');
      setRNotes('');
      if (res.soil_warning) setRemNotice(res.soil_warning);
      const remRes = await api.get<{ reminders: any[]; history: any[] }>('/api/reminders');
      setReminders(remRes.reminders);
      setHistory(remRes.history);
    } catch (err: any) {
      setRemNotice(err.message);
    }
  };

  const handleGenerateSchedule = async () => {
    if (!selectedPlantId) return;
    setRemNotice('');
    try {
      await api.post(`/api/reminders/generate/${selectedPlantId}`, {});
      setRemNotice('Generated species-specific care schedule using verified plant care requirements and latest soil check.');
      const remRes = await api.get<{ reminders: any[]; history: any[] }>('/api/reminders');
      setReminders(remRes.reminders);
      setHistory(remRes.history);
    } catch (err: any) {
      setRemNotice(err.message);
    }
  };

  const handleComplete = async (id: number) => {
    await api.post(`/api/reminders/${id}/complete`, {});
    const remRes = await api.get<{ reminders: any[]; history: any[] }>('/api/reminders');
    setReminders(remRes.reminders);
    setHistory(remRes.history);
  };

  const handlePostpone = async (id: number) => {
    await api.post(`/api/reminders/${id}/postpone`, { days: 2, reason: 'Postponed +2 days' });
    const remRes = await api.get<{ reminders: any[]; history: any[] }>('/api/reminders');
    setReminders(remRes.reminders);
    setHistory(remRes.history);
  };

  const handleDeleteReminder = async (id: number) => {
    if (!window.confirm('Delete this reminder? This cannot be undone.')) return;
    await api.del(`/api/reminders/${id}`);
    setReminders((prev) => prev.filter((r) => r.id !== id));
  };

  const handleSoilAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlantId || !soilFile) return;
    setSoilLoading(true);
    setSoilError('');
    setSoilResult(null);
    try {
      const form = new FormData();
      form.append('image', soilFile);
      form.append('physical_sensor_connected', String(sensorConnected));
      if (sensorConnected && sensorReading) {
        form.append('physical_sensor_reading', sensorReading);
        form.append('physical_sensor_label', sensorLabel || 'External Soil Sensor');
      }
      const res = await api.post<any>(`/api/plants/${selectedPlantId}/soil`, form);
      setSoilResult(res);
      const hist = await api.get<{ soil_analyses: any[] }>(`/api/plants/${selectedPlantId}/soil`);
      setSoilHistory(hist.soil_analyses);
    } catch (err: any) {
      setSoilError(err.message);
    } finally {
      setSoilLoading(false);
    }
  };

  const handleCreateJournal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPlantId || !jTitle) return;
    setJError('');
    try {
      const form = new FormData();
      form.append('saved_plant_id', String(selectedPlantId));
      form.append('title', jTitle);
      form.append('notes', jNotes);
      form.append('planting_date', jDate);
      form.append('care_activity', jActivity);
      if (jPhoto) form.append('photo', jPhoto);
      await api.post('/api/journal', form);
      setJTitle('');
      setJNotes('');
      setJDate('');
      setJActivity('');
      setJPhoto(null);
      const jRes = await api.get<{ entries: any[] }>('/api/journal');
      setJournalEntries(jRes.entries);
    } catch (err: any) {
      setJError(err.message);
    }
  };

  const handleMedicinalScan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!medFile) return;
    setMedLoading(true);
    setMedError('');
    setMedResult(null);
    try {
      const form = new FormData();
      form.append('image', medFile);
      const res = await api.post<any>('/api/medicinal/lookup-image', form);
      setMedResult(res);
    } catch (err: any) {
      setMedError(err.message);
    } finally {
      setMedLoading(false);
    }
  };

  if (loading) return <LoadingState label="Loading Plant Care workspace..." />;

  const todayStr = new Date().toISOString().slice(0, 10);
  const todaysTasks = reminders.filter((r) => r.status !== 'completed' && r.due_at <= todayStr);
  const upcomingTasks = reminders.filter((r) => r.status !== 'completed' && r.due_at > todayStr);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Plant Care & Diagnostics</h1>
          <p className="page-subtitle">
            Smart reminders, soil surface image estimation, personal plant journal, and BSI medicinal verification.
          </p>
        </div>
        <button type="button" className="btn btn-outline" onClick={requestBrowserNotifications}>
          <Bell size={16} /> Enable Notifications
        </button>
      </div>

      <div className="pill-tabs" style={{ marginBottom: 18 }}>
        <button type="button" className={`pill-tab ${tab === 'reminders' ? 'active' : ''}`} onClick={() => setTab('reminders')}>
          <CalendarCheck2 size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Smart Reminders
        </button>
        <button type="button" className={`pill-tab ${tab === 'soil' ? 'active' : ''}`} onClick={() => setTab('soil')}>
          <Droplets size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Soil Moisture Analysis
        </button>
        <button type="button" className={`pill-tab ${tab === 'journal' ? 'active' : ''}`} onClick={() => setTab('journal')}>
          <BookOpen size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Personal Plant Journal
        </button>
        <button type="button" className={`pill-tab ${tab === 'medicinal-scan' ? 'active' : ''}`} onClick={() => setTab('medicinal-scan')}>
          <FlaskConical size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Medicinal Lookup (BSI)
        </button>
      </div>

      {plants.length > 0 && tab !== 'medicinal-scan' && (
        <Card style={{ marginBottom: 18, padding: 14 }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <label style={{ fontWeight: 600, fontSize: '0.9rem' }}>Active Verified Plant:</label>
            <select
              className="field-select"
              style={{ maxWidth: 340 }}
              value={selectedPlantId}
              onChange={(e) => setSelectedPlantId(e.target.value ? Number(e.target.value) : '')}
            >
              {plants.map((p) => (
                <option key={p.saved_plant_id} value={p.saved_plant_id}>
                  {p.nickname || p.common_name} ({p.scientific_name})
                </option>
              ))}
            </select>
          </div>
        </Card>
      )}

      {tab === 'reminders' && (
        <div>
          {remNotice && (
            <div style={{ marginBottom: 14 }}>
              <AlertBox variant="info">{remNotice}</AlertBox>
            </div>
          )}

          {plants.length === 0 ? (
            <EmptyState
              icon={<CalendarCheck2 size={22} />}
              title="No verified plants for scheduling"
              description="Scan and save a real plant first so reminders follow its species care requirements."
              action={
                <button type="button" className="btn btn-primary" onClick={() => onNavigate('scanner')}>
                  Open Plant Scanner
                </button>
              }
            />
          ) : (
            <div className="grid-2" style={{ alignItems: 'start' }}>
              <Card>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
                  <h2 style={{ margin: 0, fontSize: '1.08rem' }}>Create Care Reminder</h2>
                  <button type="button" className="pill-tab" onClick={handleGenerateSchedule}>
                    Auto-Generate From Species
                  </button>
                </div>
                <form onSubmit={handleCreateReminder} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <select className="field-select" value={rType} onChange={(e) => setRType(e.target.value)}>
                    <option value="watering">Watering</option>
                    <option value="fertilising">Fertilising</option>
                    <option value="pruning">Pruning</option>
                    <option value="repotting">Repotting</option>
                    <option value="custom">Custom Care Task</option>
                  </select>
                  <input
                    className="field-input"
                    placeholder="Reminder title (e.g. Check topsoil & water)"
                    value={rTitle}
                    onChange={(e) => setRTitle(e.target.value)}
                    required
                  />
                  <div className="grid-2">
                    <input type="date" className="field-input" value={rDue} onChange={(e) => setRDue(e.target.value)} required />
                    <input
                      type="number"
                      className="field-input"
                      placeholder="Repeat every (days)"
                      value={rInterval}
                      onChange={(e) => setRInterval(e.target.value)}
                    />
                  </div>
                  <textarea
                    className="field-textarea"
                    rows={2}
                    placeholder="Care notes..."
                    value={rNotes}
                    onChange={(e) => setRNotes(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary">
                    <Plus size={16} /> Add Reminder
                  </button>
                </form>
              </Card>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
                <Card>
                  <h3 style={{ margin: '0 0 10px', fontSize: '1.05rem' }}>Today's Tasks ({todaysTasks.length})</h3>
                  {todaysTasks.length === 0 ? (
                    <Surface>No tasks due today.</Surface>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {todaysTasks.map((r) => (
                        <Surface key={r.id}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                            <div>
                              <div style={{ fontWeight: 700 }}>{r.title}</div>
                              <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                                {r.common_name} • {r.task_type} • Due {r.due_at}
                              </div>
                            </div>
                            <div style={{ display: 'flex', gap: 6 }}>
                              <button type="button" className="pill-tab" onClick={() => handleComplete(r.id)}>Done</button>
                              <button type="button" className="pill-tab" onClick={() => handlePostpone(r.id)}>+2d</button>
                              <button type="button" className="pill-tab" onClick={() => handleDeleteReminder(r.id)}>
                                <Trash2 size={13} />
                              </button>
                            </div>
                          </div>
                          {r.soil_hold_watering && (
                            <div style={{ marginTop: 8 }}>
                              <AlertBox variant="warning">
                                Latest soil check appeared excessively wet—verify soil before watering.
                              </AlertBox>
                            </div>
                          )}
                        </Surface>
                      ))}
                    </div>
                  )}
                </Card>

                <Card>
                  <h3 style={{ margin: '0 0 10px', fontSize: '1.05rem' }}>Upcoming Tasks ({upcomingTasks.length})</h3>
                  {upcomingTasks.length === 0 ? (
                    <Surface>No upcoming tasks scheduled.</Surface>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      {upcomingTasks.map((r) => (
                        <Surface key={r.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <div>
                            <div style={{ fontWeight: 600 }}>{r.title}</div>
                            <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                              {r.common_name} • Due {r.due_at}
                            </div>
                          </div>
                          <div style={{ display: 'flex', gap: 6 }}>
                            <button type="button" className="pill-tab" onClick={() => handleComplete(r.id)}>Complete</button>
                            <button type="button" className="pill-tab" onClick={() => handlePostpone(r.id)}>Postpone</button>
                          </div>
                        </Surface>
                      ))}
                    </div>
                  )}
                </Card>

                {history.length > 0 && (
                  <Card>
                    <h3 style={{ margin: '0 0 10px', fontSize: '1rem' }}>
                      <Clock size={15} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Reminder History
                    </h3>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, fontSize: '0.84rem', color: 'var(--text-secondary)' }}>
                      {history.slice(0, 8).map((h) => (
                        <div key={h.id}>
                          <strong>{h.action}</strong> — {h.title} ({h.created_at})
                        </div>
                      ))}
                    </div>
                  </Card>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'soil' && (
        <div>
          {plants.length === 0 ? (
            <EmptyState
              icon={<Droplets size={22} />}
              title="Select a verified plant first"
              description="Soil moisture guidance combines visible soil cues with a saved plant's species watering needs."
              action={
                <button type="button" className="btn btn-primary" onClick={() => onNavigate('scanner')}>
                  Scan a Plant
                </button>
              }
            />
          ) : (
            <div className="grid-2" style={{ alignItems: 'start' }}>
              <Card>
                <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Soil Surface Image Analysis</h2>
                <AlertBox variant="info">
                  Estimated soil condition from image. For accurate soil moisture percentage, connect a physical soil moisture sensor.
                </AlertBox>

                <form onSubmit={handleSoilAnalyze} style={{ display: 'flex', flexDirection: 'column', gap: 12, marginTop: 14 }}>
                  <input
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(e) => setSoilFile(e.target.files?.[0] || null)}
                    required
                  />
                  <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: '0.88rem' }}>
                    <input
                      type="checkbox"
                      checked={sensorConnected}
                      onChange={(e) => setSensorConnected(e.target.checked)}
                    />
                    I have a physical soil moisture sensor reading to record separately
                  </label>

                  {sensorConnected && (
                    <div className="grid-2">
                      <input
                        className="field-input"
                        placeholder="Sensor label (e.g. Probe A)"
                        value={sensorLabel}
                        onChange={(e) => setSensorLabel(e.target.value)}
                      />
                      <input
                        type="number"
                        step="0.1"
                        className="field-input"
                        placeholder="Actual sensor % reading"
                        value={sensorReading}
                        onChange={(e) => setSensorReading(e.target.value)}
                      />
                    </div>
                  )}

                  {soilError && <AlertBox variant="danger">{soilError}</AlertBox>}

                  <button type="submit" className="btn btn-primary" disabled={soilLoading || !soilFile}>
                    {soilLoading ? 'Analysing Soil...' : 'Analyse Soil Condition'}
                  </button>
                </form>
              </Card>

              <Card>
                <h2 style={{ margin: '0 0 12px', fontSize: '1.08rem' }}>Soil Estimation & History</h2>
                {soilResult && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 14 }}>
                    <AlertBox variant={soilResult.excessively_wet_warning ? 'warning' : 'success'} title={`Estimated Condition: ${soilResult.estimated_condition}`}>
                      {soilResult.visual_evidence}
                    </AlertBox>
                    <Surface>
                      <div style={{ fontWeight: 600, marginBottom: 4 }}>Watering Guidance</div>
                      <div style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{soilResult.watering_guidance}</div>
                    </Surface>
                    {soilResult.physical_sensor_connected && (
                      <Surface>
                        <strong>Physical Sensor Reading ({soilResult.physical_sensor_label}):</strong>{' '}
                        {soilResult.physical_sensor_reading}
                        {soilResult.physical_sensor_unit}
                      </Surface>
                    )}
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{soilResult.disclaimer}</div>
                  </div>
                )}

                {soilHistory.length === 0 ? (
                  <Surface>No soil analyses recorded for this plant yet.</Surface>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {soilHistory.map((s) => (
                      <Surface key={s.id} style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
                        <img src={s.image_url} alt={s.estimated_condition} style={{ width: 58, height: 58, objectFit: 'cover', borderRadius: 12 }} />
                        <div>
                          <div style={{ fontWeight: 700 }}>{s.estimated_condition}</div>
                          <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{s.created_at}</div>
                          <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>{s.visual_evidence}</div>
                        </div>
                      </Surface>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </div>
      )}

      {tab === 'journal' && (
        <div>
          {plants.length > 0 && (
            <Card style={{ marginBottom: 18 }}>
              <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>New Journal Entry</h2>
              {jError && <div style={{ marginBottom: 10 }}><AlertBox variant="danger">{jError}</AlertBox></div>}
              <form onSubmit={handleCreateJournal} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div className="grid-3">
                  <input className="field-input" placeholder="Entry title" value={jTitle} onChange={(e) => setJTitle(e.target.value)} required />
                  <input type="date" className="field-input" value={jDate} onChange={(e) => setJDate(e.target.value)} />
                  <input className="field-input" placeholder="Care activity" value={jActivity} onChange={(e) => setJActivity(e.target.value)} />
                </div>
                <textarea className="field-textarea" rows={2} placeholder="Growth observations and care notes..." value={jNotes} onChange={(e) => setJNotes(e.target.value)} />
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                  <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setJPhoto(e.target.files?.[0] || null)} />
                  <button type="submit" className="btn btn-primary">Save Entry</button>
                </div>
              </form>
            </Card>
          )}

          {journalEntries.length === 0 ? (
            <EmptyState
              icon={<BookOpen size={22} />}
              title="Your plant journal is empty. Scan your first real plant to get started."
              action={
                <button type="button" className="btn btn-primary" onClick={() => onNavigate('scanner')}>
                  Open Plant Scanner
                </button>
              }
            />
          ) : (
            <div className="grid-2">
              {journalEntries.map((entry) => (
                <Card key={entry.id}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                    <div>
                      <strong>{entry.title}</strong>
                      <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                        {entry.common_name} (<em>{entry.scientific_name}</em>) • {entry.created_at}
                      </div>
                    </div>
                  </div>
                  {entry.photo_path && (
                    <div style={{ display: 'flex', gap: 10, marginBottom: 10 }}>
                      <img src={entry.plant_original_image} alt="Before" style={{ width: '48%', height: 120, objectFit: 'cover', borderRadius: 12 }} />
                      <img src={entry.photo_path} alt="Growth" style={{ width: '48%', height: 120, objectFit: 'cover', borderRadius: 12 }} />
                    </div>
                  )}
                  <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{entry.notes}</p>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'medicinal-scan' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <Card>
            <h2 style={{ margin: '0 0 8px', fontSize: '1.08rem' }}>Two-Stage Medicinal Plant Verification</h2>
            <p style={{ fontSize: '0.86rem', color: 'var(--text-muted)', marginTop: 0 }}>
              Stage 1 validates the photograph as a genuine living plant and identifies its species. Stage 2 verifies
              the identified species against the official Botanical Survey of India (BSI) Medicinal Plant Database.
            </p>
            <form onSubmit={handleMedicinalScan} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setMedFile(e.target.files?.[0] || null)}
                required
              />
              <button type="submit" className="btn btn-primary" disabled={medLoading || !medFile}>
                {medLoading ? 'Verifying Stage 1 & 2...' : 'Verify Medicinal Plant'}
              </button>
            </form>
          </Card>

          <Card>
            <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Verification Outcome</h2>
            {medLoading && <LoadingState label="Validating plant and searching BSI Medicinal Plant Database..." />}
            {medError && <AlertBox variant="danger">{medError}</AlertBox>}
            {medResult && !medResult.medicinal_verified && (
              <AlertBox variant="warning">{medResult.message}</AlertBox>
            )}
            {medResult?.medicinal_verified && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <AlertBox variant="info">{medResult.safety_notice}</AlertBox>
                <Surface>
                  <div><strong>Scientific Name:</strong> <em>{medResult.scientific_name}</em></div>
                  <div><strong>Family:</strong> {medResult.botanical_family}</div>
                  <div><strong>Common Names:</strong> {medResult.common_names}</div>
                  <div><strong>Traditional Uses (BSI):</strong> {medResult.traditional_uses}</div>
                  <div><strong>Region:</strong> {medResult.native_region_country}</div>
                </Surface>
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
};
