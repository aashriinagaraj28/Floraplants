import React, { useEffect, useState } from 'react';
import {
  Activity,
  BookOpen,
  Compass,
  ExternalLink,
  FlaskConical,
  HeartPulse,
  Share2,
  Sprout,
  Trash2,
} from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, Card, EmptyState, LoadingState, Surface } from '../components/UI';
import { NavSection } from '../components/Layout';

type DetailTab = 'overview' | 'care' | 'disease' | 'medicinal' | 'placement' | 'journal';

export const MyPlantsPage: React.FC<{ onNavigate: (s: NavSection) => void }> = ({ onNavigate }) => {
  const [plants, setPlants] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<any>(null);
  const [tab, setTab] = useState<DetailTab>('overview');
  const [error, setError] = useState('');

  // Feature states
  const [careGuide, setCareGuide] = useState<any>(null);
  const [careLoading, setCareLoading] = useState(false);

  const [medicinal, setMedicinal] = useState<any>(null);
  const [medLoading, setMedLoading] = useState(false);

  const [diagnoses, setDiagnoses] = useState<any[]>([]);
  const [diagFile, setDiagFile] = useState<File | null>(null);
  const [diagParentId, setDiagParentId] = useState<number | null>(null);
  const [diagLoading, setDiagLoading] = useState(false);
  const [diagError, setDiagError] = useState('');

  const [env, setEnv] = useState({
    setting: 'indoor',
    sunlight: 'bright_indirect',
    temperature_c: 22,
    humidity_pct: 55,
    ventilation: 'moderate',
  });
  const [placement, setPlacement] = useState<any>(null);

  const [journal, setJournal] = useState<any[]>([]);
  const [jTitle, setJTitle] = useState('');
  const [jNotes, setJNotes] = useState('');
  const [jDate, setJDate] = useState('');
  const [jActivity, setJActivity] = useState('');
  const [jType, setJType] = useState('observation');
  const [jPhoto, setJPhoto] = useState<File | null>(null);
  const [jError, setJError] = useState('');

  const loadPlants = async () => {
    setLoading(true);
    try {
      const res = await api.get<{ plants: any[] }>('/api/plants');
      setPlants(res.plants);
      if (res.plants.length > 0 && !selectedId) {
        setSelectedId(res.plants[0].saved_plant_id);
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPlants();
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setDetail(null);
    setCareGuide(null);
    setMedicinal(null);
    setPlacement(null);
    api.get<any>(`/api/plants/${selectedId}`).then(setDetail).catch((e) => setError(e.message));
    api.get<{ diagnoses: any[] }>(`/api/plants/${selectedId}/diagnoses`).then((r) => setDiagnoses(r.diagnoses)).catch(() => {});
    api.get<{ entries: any[] }>(`/api/journal?saved_plant_id=${selectedId}`).then((r) => setJournal(r.entries)).catch(() => {});
  }, [selectedId]);

  const loadCareGuide = async () => {
    if (!selectedId) return;
    setCareLoading(true);
    try {
      const res = await api.get<any>(`/api/plants/${selectedId}/care-guide`);
      setCareGuide(res);
    } finally {
      setCareLoading(false);
    }
  };

  const loadMedicinal = async () => {
    if (!selectedId) return;
    setMedLoading(true);
    try {
      const res = await api.get<any>(`/api/plants/${selectedId}/medicinal`);
      setMedicinal(res);
    } finally {
      setMedLoading(false);
    }
  };

  useEffect(() => {
    if (tab === 'care' && !careGuide) loadCareGuide();
    if (tab === 'medicinal' && !medicinal) loadMedicinal();
  }, [tab, selectedId]);

  const handleToggleShare = async () => {
    if (!detail) return;
    const res = await api.post<any>(`/api/plants/${detail.saved_plant_id}/share`, {
      enable: !detail.is_public_shared,
    });
    setDetail({ ...detail, ...res });
  };

  const handleDeletePlant = async (id: number) => {
    if (!window.confirm('Delete this saved plant? This cannot be undone.')) return;
    await api.del(`/api/plants/${id}`);
    setSelectedId(null);
    setDetail(null);
    loadPlants();
  };

  const handleDiagnose = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId || !diagFile) return;
    setDiagLoading(true);
    setDiagError('');
    try {
      const form = new FormData();
      form.append('image', diagFile);
      if (diagParentId) form.append('parent_diagnosis_id', String(diagParentId));
      await api.post(`/api/plants/${selectedId}/diagnose`, form);
      setDiagFile(null);
      setDiagParentId(null);
      const r = await api.get<{ diagnoses: any[] }>(`/api/plants/${selectedId}/diagnoses`);
      setDiagnoses(r.diagnoses);
    } catch (err: any) {
      setDiagError(err.message);
    } finally {
      setDiagLoading(false);
    }
  };

  const handlePlacement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;
    const res = await api.post<any>(`/api/plants/${selectedId}/placement`, env);
    setPlacement(res);
  };

  const handleAddJournal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId || !jTitle) return;
    setJError('');
    try {
      const form = new FormData();
      form.append('saved_plant_id', String(selectedId));
      form.append('title', jTitle);
      form.append('notes', jNotes);
      form.append('planting_date', jDate);
      form.append('care_activity', jActivity);
      form.append('entry_type', jType);
      if (jPhoto) form.append('photo', jPhoto);
      await api.post('/api/journal', form);
      setJTitle('');
      setJNotes('');
      setJDate('');
      setJActivity('');
      setJPhoto(null);
      const r = await api.get<{ entries: any[] }>(`/api/journal?saved_plant_id=${selectedId}`);
      setJournal(r.entries);
    } catch (err: any) {
      setJError(err.message);
    }
  };

  const handleDeleteJournal = async (id: number) => {
    if (!window.confirm('Delete this journal entry? This cannot be undone.')) return;
    await api.del(`/api/journal/${id}`);
    setJournal((prev) => prev.filter((x) => x.id !== id));
  };

  if (loading) return <LoadingState label="Loading your verified plant collection..." />;

  if (!plants.length) {
    return (
      <div>
        <div className="page-header">
          <div>
            <h1 className="page-title">My Plants</h1>
            <p className="page-subtitle">Verified botanical profiles, health history, care guides, and medicinal data.</p>
          </div>
        </div>
        <EmptyState
          icon={<Sprout size={24} />}
          title="No verified plants saved yet"
          description="Only plants that pass authenticity validation and confident botanical identification can be saved here."
          action={
            <button type="button" className="btn btn-primary" onClick={() => onNavigate('scanner')}>
              Scan Your First Plant
            </button>
          }
        />
      </div>
    );
  }

  const careCards = careGuide?.guide
    ? [
        ['Watering Requirements', careGuide.guide.watering_requirements],
        ['Sunlight Requirements', careGuide.guide.sunlight_requirements],
        ['Suitable Temperature', careGuide.guide.suitable_temperature],
        ['Humidity Requirements', careGuide.guide.humidity_requirements],
        ['Soil Type', careGuide.guide.soil_type],
        ['Drainage Requirements', careGuide.guide.drainage_requirements],
        ['Fertiliser Recommendations', careGuide.guide.fertiliser_recommendations],
        ['Pruning Instructions', careGuide.guide.pruning_instructions],
        ['Propagation Methods', careGuide.guide.propagation_methods],
        ['Common Problems', careGuide.guide.common_problems],
        ['Toxicity & Safety', careGuide.guide.toxicity_and_safety],
        ['Seasonal Care', careGuide.guide.seasonal_care],
      ]
    : [];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">My Plants</h1>
          <p className="page-subtitle">Select any verified plant to inspect care, disease diagnosis, medicinal data, placement, or journal.</p>
        </div>
      </div>

      {error && <AlertBox variant="danger">{error}</AlertBox>}

      <div className="pill-tabs" style={{ marginBottom: 18 }}>
        {plants.map((p) => (
          <button
            key={p.saved_plant_id}
            type="button"
            className={`pill-tab ${selectedId === p.saved_plant_id ? 'active' : ''}`}
            onClick={() => setSelectedId(p.saved_plant_id)}
          >
            {p.nickname || p.common_name}
          </button>
        ))}
      </div>

      {detail && (
        <Card>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center', marginBottom: 18 }}>
            <img
              src={detail.image_url}
              alt={detail.common_name}
              style={{ width: 96, height: 96, objectFit: 'cover', borderRadius: 18 }}
            />
            <div style={{ flex: 1, minWidth: 200 }}>
              <h2 style={{ margin: 0, fontSize: '1.4rem' }}>{detail.nickname || detail.common_name}</h2>
              <div style={{ fontStyle: 'italic', color: 'var(--accent-secondary)', marginTop: 2 }}>
                {detail.scientific_name}
              </div>
              <div style={{ fontSize: '0.86rem', color: 'var(--text-muted)', marginTop: 4 }}>
                Family: {detail.botanical_family} • Confidence: {Math.round((detail.confidence_score || 0) * 100)}%
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
                <span className={`tag-pill ${detail.usda_verified ? 'success' : 'warning'}`}>
                  {detail.usda_verified ? `USDA Verified (${detail.usda_symbol})` : 'USDA Unavailable'}
                </span>
                <span className={`tag-pill ${detail.bsi_medicinal_verified ? 'success' : 'warning'}`}>
                  {detail.bsi_medicinal_verified ? 'BSI Medicinal Verified' : 'BSI Medicinal Unchecked/Unavailable'}
                </span>
              </div>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-outline" onClick={handleToggleShare}>
                <Share2 size={16} /> {detail.is_public_shared ? 'Shared Publicly' : 'Share Profile'}
              </button>
              <button type="button" className="btn btn-danger" onClick={() => handleDeletePlant(detail.saved_plant_id)}>
                <Trash2 size={16} /> Remove
              </button>
            </div>
          </div>

          {detail.is_public_shared && detail.share_token && (
            <div style={{ marginBottom: 16 }}>
              <AlertBox variant="success" title="Public Verified Plant Link Active">
                Shareable API/profile token: <code>{detail.share_token}</code> —{' '}
                <a href={`/?share=${detail.share_token}`}>Open Shared Card</a>
              </AlertBox>
            </div>
          )}

          <div className="pill-tabs" style={{ marginBottom: 18 }}>
            <button type="button" className={`pill-tab ${tab === 'overview' ? 'active' : ''}`} onClick={() => setTab('overview')}>
              <Sprout size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Overview
            </button>
            <button type="button" className={`pill-tab ${tab === 'care' ? 'active' : ''}`} onClick={() => setTab('care')}>
              <BookOpen size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Care Guide
            </button>
            <button type="button" className={`pill-tab ${tab === 'disease' ? 'active' : ''}`} onClick={() => setTab('disease')}>
              <HeartPulse size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Disease Diagnosis
            </button>
            <button type="button" className={`pill-tab ${tab === 'medicinal' ? 'active' : ''}`} onClick={() => setTab('medicinal')}>
              <FlaskConical size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Medicinal (BSI)
            </button>
            <button type="button" className={`pill-tab ${tab === 'placement' ? 'active' : ''}`} onClick={() => setTab('placement')}>
              <Compass size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Placement Advisor
            </button>
            <button type="button" className={`pill-tab ${tab === 'journal' ? 'active' : ''}`} onClick={() => setTab('journal')}>
              <Activity size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Journal
            </button>
          </div>

          {tab === 'overview' && (
            <div className="grid-2">
              <Surface>
                <h3 style={{ margin: '0 0 8px', fontSize: '1rem' }}>Botanical Summary</h3>
                <p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
                  {detail.botanical_description || 'No extended description recorded.'}
                </p>
              </Surface>
              <Surface>
                <h3 style={{ margin: '0 0 8px', fontSize: '1rem' }}>USDA PLANTS Reference</h3>
                <p style={{ margin: '0 0 8px', fontSize: '0.9rem', color: 'var(--text-secondary)' }}>
                  {detail.usda_status_note}
                </p>
                {detail.usda_verified && detail.usda_record?.source_url && (
                  <a href={detail.usda_record.source_url} target="_blank" rel="noreferrer">
                    View USDA Record <ExternalLink size={13} />
                  </a>
                )}
              </Surface>
            </div>
          )}

          {tab === 'care' && (
            <div>
              {careLoading && <LoadingState label="Preparing species-specific botanical care guide..." />}
              {careGuide && !careGuide.available && (
                <AlertBox variant="warning" title="Care Guide Unavailable">
                  {careGuide.error}
                </AlertBox>
              )}
              {careGuide?.available && (
                <>
                  <Surface style={{ marginBottom: 14 }}>
                    <strong>Overview:</strong> {careGuide.guide.overview}
                  </Surface>
                  <div className="grid-3">
                    {careCards.map(([title, body]) => (
                      <Surface key={title}>
                        <div style={{ fontWeight: 700, fontSize: '0.9rem', marginBottom: 6, color: 'var(--accent-secondary)' }}>
                          {title}
                        </div>
                        <div style={{ fontSize: '0.86rem', color: 'var(--text-secondary)', lineHeight: 1.45 }}>
                          {body || 'Information unavailable from verified botanical references.'}
                        </div>
                      </Surface>
                    ))}
                  </div>
                </>
              )}
            </div>
          )}

          {tab === 'disease' && (
            <div>
              <form onSubmit={handleDiagnose} style={{ marginBottom: 18 }}>
                <Surface>
                  <h3 style={{ margin: '0 0 10px', fontSize: '1rem' }}>
                    {diagParentId ? 'Upload Follow-up Recovery Photograph' : 'Analyse Plant Health Photograph'}
                  </h3>
                  {diagError && <div style={{ marginBottom: 10 }}><AlertBox variant="danger">{diagError}</AlertBox></div>}
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp"
                      onChange={(e) => setDiagFile(e.target.files?.[0] || null)}
                      required
                    />
                    <button type="submit" className="btn btn-primary" disabled={diagLoading || !diagFile}>
                      {diagLoading ? 'Analysing...' : 'Run Plant Health Diagnosis'}
                    </button>
                    {diagParentId && (
                      <button type="button" className="pill-tab" onClick={() => setDiagParentId(null)}>
                        Cancel Follow-up Mode
                      </button>
                    )}
                  </div>
                </Surface>
              </form>

              {diagnoses.length === 0 ? (
                <Surface>No health diagnoses recorded yet for this plant.</Surface>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                  {diagnoses.map((d) => {
                    const parent = d.parent_diagnosis_id
                      ? diagnoses.find((x) => x.id === d.parent_diagnosis_id)
                      : null;
                    return (
                      <Surface key={d.id}>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
                          {parent && (
                            <div>
                              <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: 4 }}>Before</div>
                              <img src={parent.image_url} alt="Before" style={{ width: 92, height: 92, objectFit: 'cover', borderRadius: 12 }} />
                            </div>
                          )}
                          <div>
                            {parent && <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: 4 }}>After</div>}
                            <img src={d.image_url} alt="Diagnosis" style={{ width: 92, height: 92, objectFit: 'cover', borderRadius: 12 }} />
                          </div>
                          <div style={{ flex: 1, minWidth: 220 }}>
                            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                              <strong>{d.possible_condition || 'Symptom Observation'}</strong>
                              <span className="tag-pill">{d.diagnosis_certainty}</span>
                              {d.severity && <span className="tag-pill warning">Severity: {d.severity}</span>}
                            </div>
                            <div style={{ fontSize: '0.86rem', marginTop: 6 }}>
                              <strong>Observed Symptoms:</strong> {(d.observed_symptoms || []).join(', ') || 'None clearly visible'}
                            </div>
                            {d.possible_causes?.length > 0 && (
                              <div style={{ fontSize: '0.85rem', marginTop: 4, color: 'var(--text-secondary)' }}>
                                <strong>Possible Causes:</strong> {d.possible_causes.join('; ')}
                              </div>
                            )}
                            {d.treatment_recommendations?.length > 0 && (
                              <div style={{ fontSize: '0.85rem', marginTop: 4, color: 'var(--text-secondary)' }}>
                                <strong>Care & Treatment:</strong> {d.treatment_recommendations.join('; ')}
                              </div>
                            )}
                            {d.recovery_comparison_note && (
                              <div style={{ fontSize: '0.85rem', marginTop: 4, color: 'var(--status-success)' }}>
                                <strong>Recovery Comparison:</strong> {d.recovery_comparison_note}
                              </div>
                            )}
                            <button
                              type="button"
                              className="pill-tab"
                              style={{ marginTop: 8 }}
                              onClick={() => setDiagParentId(d.id)}
                            >
                              Upload Follow-up Photo
                            </button>
                          </div>
                        </div>
                      </Surface>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {tab === 'medicinal' && (
            <div>
              {medLoading && <LoadingState label="Verifying species against BSI Medicinal Plant Database..." />}
              {medicinal && !medicinal.medicinal_verified && (
                <AlertBox variant="warning" title="Medicinal Verification Unavailable">
                  {medicinal.message}
                </AlertBox>
              )}
              {medicinal?.medicinal_verified && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <AlertBox variant="info" title="Botanical Survey of India (BSI) Verified Record">
                    {medicinal.safety_notice}
                  </AlertBox>
                  <div className="grid-2">
                    <Surface>
                      <div><strong>Scientific Name:</strong> <em>{medicinal.scientific_name}</em></div>
                      <div><strong>Botanical Family:</strong> {medicinal.botanical_family}</div>
                      <div><strong>BSI Common Names:</strong> {medicinal.common_names}</div>
                      <div><strong>Native Region / Country:</strong> {medicinal.native_region_country}</div>
                      <div><strong>Herbarium Barcode:</strong> {medicinal.barcode}</div>
                    </Surface>
                    <Surface>
                      <div style={{ fontWeight: 700, marginBottom: 6 }}>Documented Traditional Uses (BSI)</div>
                      <div style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
                        {medicinal.traditional_uses}
                      </div>
                      {medicinal.detail_url && (
                        <a href={medicinal.detail_url} target="_blank" rel="noreferrer" style={{ display: 'inline-block', marginTop: 8 }}>
                          View Official BSI Herbarium Sheet <ExternalLink size={13} />
                        </a>
                      )}
                    </Surface>
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === 'placement' && (
            <div>
              <form onSubmit={handlePlacement} className="grid-3" style={{ marginBottom: 16 }}>
                <div>
                  <label style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Setting</label>
                  <select className="field-select" value={env.setting} onChange={(e) => setEnv({ ...env, setting: e.target.value })}>
                    <option value="indoor">Indoor</option>
                    <option value="outdoor">Outdoor</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Available Sunlight</label>
                  <select className="field-select" value={env.sunlight} onChange={(e) => setEnv({ ...env, sunlight: e.target.value })}>
                    <option value="direct">Direct Sunlight</option>
                    <option value="bright_indirect">Bright Indirect</option>
                    <option value="medium_indirect">Medium Indirect</option>
                    <option value="low_shade">Low Light / Shade</option>
                  </select>
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Temperature (°C)</label>
                  <input
                    type="number"
                    className="field-input"
                    value={env.temperature_c}
                    onChange={(e) => setEnv({ ...env, temperature_c: Number(e.target.value) })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Humidity (%)</label>
                  <input
                    type="number"
                    className="field-input"
                    value={env.humidity_pct}
                    onChange={(e) => setEnv({ ...env, humidity_pct: Number(e.target.value) })}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>Ventilation</label>
                  <select className="field-select" value={env.ventilation} onChange={(e) => setEnv({ ...env, ventilation: e.target.value })}>
                    <option value="good">Good</option>
                    <option value="moderate">Moderate</option>
                    <option value="poor">Poor</option>
                    <option value="drafty">Drafty</option>
                  </select>
                </div>
                <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                  <button type="submit" className="btn btn-primary" style={{ width: '100%' }}>
                    Evaluate Placement
                  </button>
                </div>
              </form>

              {placement && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {placement.warnings?.map((w: string, i: number) => (
                    <AlertBox key={i} variant="warning">{w}</AlertBox>
                  ))}
                  <div className="grid-2">
                    {placement.recommended_locations?.map((loc: any, idx: number) => (
                      <Surface key={idx}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                          <strong>{loc.location}</strong>
                          <span className={`tag-pill ${loc.suitability === 'Suitable' ? 'success' : 'warning'}`}>
                            {loc.suitability}
                          </span>
                        </div>
                        <div style={{ fontSize: '0.86rem', color: 'var(--text-secondary)' }}>{loc.why}</div>
                      </Surface>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === 'journal' && (
            <div>
              <form onSubmit={handleAddJournal} style={{ marginBottom: 16 }}>
                <Surface style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <h3 style={{ margin: 0, fontSize: '1rem' }}>Add Growth or Care Entry</h3>
                  {jError && <AlertBox variant="danger">{jError}</AlertBox>}
                  <div className="grid-2">
                    <input className="field-input" placeholder="Entry title" value={jTitle} onChange={(e) => setJTitle(e.target.value)} required />
                    <select className="field-select" value={jType} onChange={(e) => setJType(e.target.value)}>
                      <option value="observation">Observation</option>
                      <option value="growth">Growth Update</option>
                      <option value="care">Care Activity</option>
                      <option value="planting">Planting Record</option>
                    </select>
                    <input type="date" className="field-input" value={jDate} onChange={(e) => setJDate(e.target.value)} />
                    <input className="field-input" placeholder="Care activity (e.g. Repotted, Pruned)" value={jActivity} onChange={(e) => setJActivity(e.target.value)} />
                  </div>
                  <textarea className="field-textarea" rows={2} placeholder="Notes & observations..." value={jNotes} onChange={(e) => setJNotes(e.target.value)} />
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                    <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setJPhoto(e.target.files?.[0] || null)} />
                    <button type="submit" className="btn btn-primary">Save Journal Entry</button>
                  </div>
                </Surface>
              </form>

              {journal.length === 0 ? (
                <Surface>Your plant journal is empty. Scan your first real plant to get started.</Surface>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {journal.map((entry) => (
                    <Surface key={entry.id} style={{ display: 'flex', gap: 14, alignItems: 'flex-start' }}>
                      {entry.photo_path && (
                        <div style={{ display: 'flex', gap: 6 }}>
                          <img src={entry.plant_original_image} alt="Original" style={{ width: 64, height: 64, objectFit: 'cover', borderRadius: 10 }} title="Original" />
                          <img src={entry.photo_path} alt="Growth" style={{ width: 64, height: 64, objectFit: 'cover', borderRadius: 10 }} title="Update" />
                        </div>
                      )}
                      <div style={{ flex: 1 }}>
                        <div style={{ fontWeight: 700 }}>{entry.title}</div>
                        <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                          {entry.entry_type} • {entry.created_at} {entry.planting_date && `• Planted: ${entry.planting_date}`}
                        </div>
                        {entry.notes && <div style={{ fontSize: '0.88rem', marginTop: 6 }}>{entry.notes}</div>}
                      </div>
                      <button type="button" className="btn btn-danger" onClick={() => handleDeleteJournal(entry.id)}>
                        <Trash2 size={14} />
                      </button>
                    </Surface>
                  ))}
                </div>
              )}
            </div>
          )}
        </Card>
      )}
    </div>
  );
};
