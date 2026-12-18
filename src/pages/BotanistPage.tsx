import React, { useEffect, useState } from 'react';
import { Bot, Send, ShieldCheck, UserCheck } from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, Card, LoadingState, Surface } from '../components/UI';

export const BotanistPage: React.FC = () => {
  const [mode, setMode] = useState<'ai' | 'expert'>('ai');
  const [plants, setPlants] = useState<any[]>([]);
  const [conversations, setConversations] = useState<any[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [selectedPlantId, setSelectedPlantId] = useState('');
  const [message, setMessage] = useState('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [sending, setSending] = useState(false);
  const [aiError, setAiError] = useState('');

  // Feature 12: Genuine Expert Assistance
  const [experts, setExperts] = useState<any[]>([]);
  const [requests, setRequests] = useState<any[]>([]);
  const [expSubject, setExpSubject] = useState('');
  const [expQuestion, setExpQuestion] = useState('');
  const [expPlantId, setExpPlantId] = useState('');
  const [expId, setExpId] = useState('');
  const [expPhoto, setExpPhoto] = useState<File | null>(null);
  const [expError, setExpError] = useState('');
  const [expSuccess, setExpSuccess] = useState('');

  const loadData = async () => {
    const [pRes, cRes, eRes, rRes] = await Promise.all([
      api.get<{ plants: any[] }>('/api/plants'),
      api.get<{ conversations: any[] }>('/api/botanist/conversations'),
      api.get<{ experts: any[] }>('/api/experts'),
      api.get<{ requests: any[] }>('/api/experts/requests'),
    ]);
    setPlants(pRes.plants);
    setConversations(cRes.conversations);
    setExperts(eRes.experts);
    setRequests(rRes.requests);
    if (cRes.conversations.length > 0 && !activeConvId) {
      setActiveConvId(cRes.conversations[0].id);
    }
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, []);

  const handleNewConversation = async () => {
    const plantObj = plants.find((p) => p.saved_plant_id === Number(selectedPlantId));
    const title = plantObj ? `${plantObj.common_name} Consultation` : 'General Botany Chat';
    const res = await api.post<{ id: number }>('/api/botanist/conversations', {
      saved_plant_id: selectedPlantId ? Number(selectedPlantId) : null,
      title,
    });
    await loadData();
    setActiveConvId(res.id);
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!message.trim()) return;
    setAiError('');
    setSending(true);
    try {
      let convId = activeConvId;
      if (!convId) {
        const res = await api.post<{ id: number }>('/api/botanist/conversations', {
          saved_plant_id: selectedPlantId ? Number(selectedPlantId) : null,
          title: 'Botanical Consultation',
        });
        convId = res.id;
        setActiveConvId(convId);
      }

      const form = new FormData();
      form.append('message', message);
      if (photo) form.append('image', photo);
      await api.post(`/api/botanist/conversations/${convId}/messages`, form);
      setMessage('');
      setPhoto(null);
      await loadData();
    } catch (err: any) {
      setAiError(err.message);
    } finally {
      setSending(false);
    }
  };

  const handleExpertSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setExpError('');
    setExpSuccess('');
    try {
      const form = new FormData();
      form.append('subject', expSubject);
      form.append('question', expQuestion);
      if (expPlantId) form.append('saved_plant_id', expPlantId);
      if (expId) form.append('assigned_expert_id', expId);
      if (expPhoto) form.append('image', expPhoto);
      await api.post('/api/experts/requests', form);
      setExpSubject('');
      setExpQuestion('');
      setExpPhoto(null);
      setExpSuccess('Assistance request submitted.');
      loadData();
    } catch (err: any) {
      setExpError(err.message);
    }
  };

  const activeConv = conversations.find((c) => c.id === activeConvId);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">AI Botanist & Expert Assistance</h1>
          <p className="page-subtitle">
            AI-powered botanical Q&A (clearly labeled) and genuine plant expert assistance requests.
          </p>
        </div>
      </div>

      <div className="pill-tabs" style={{ marginBottom: 18 }}>
        <button type="button" className={`pill-tab ${mode === 'ai' ? 'active' : ''}`} onClick={() => setMode('ai')}>
          <Bot size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> AI Botanist Chat
        </button>
        <button type="button" className={`pill-tab ${mode === 'expert' ? 'active' : ''}`} onClick={() => setMode('expert')}>
          <UserCheck size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Human Expert Assistance
        </button>
      </div>

      {mode === 'ai' && (
        <div className="grid-2" style={{ gridTemplateColumns: 'minmax(240px, 1fr) minmax(320px, 2fr)', alignItems: 'start' }}>
          <Card>
            <h3 style={{ margin: '0 0 10px', fontSize: '1rem' }}>New Consultation</h3>
            <select className="field-select" value={selectedPlantId} onChange={(e) => setSelectedPlantId(e.target.value)} style={{ marginBottom: 10 }}>
              <option value="">General Botany (No specific plant)</option>
              {plants.map((p) => (
                <option key={p.saved_plant_id} value={p.saved_plant_id}>
                  {p.nickname || p.common_name} ({p.scientific_name})
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-primary" style={{ width: '100%', marginBottom: 16 }} onClick={handleNewConversation}>
              Start New Chat
            </button>

            <div style={{ fontWeight: 600, fontSize: '0.88rem', marginBottom: 8 }}>Conversation History</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {conversations.length === 0 ? (
                <Surface>No chats yet.</Surface>
              ) : (
                conversations.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    className={`pill-tab ${activeConvId === c.id ? 'active' : ''}`}
                    style={{ textAlign: 'left', borderRadius: 12 }}
                    onClick={() => setActiveConvId(c.id)}
                  >
                    {c.title}
                  </button>
                ))
              )}
            </div>
          </Card>

          <Card>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
              <h3 style={{ margin: 0, fontSize: '1.08rem' }}>{activeConv?.title || 'AI Botanist Assistant'}</h3>
              <span className="tag-pill">AI-Generated Guidance</span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 400, overflowY: 'auto', marginBottom: 14 }}>
              {!activeConv?.messages?.length ? (
                <Surface>
                  Ask about watering, sunlight, soil, pruning, propagation, plant safety, or attach a genuine plant photograph.
                </Surface>
              ) : (
                activeConv.messages.map((m: any) => (
                  <Surface
                    key={m.id}
                    style={{
                      alignSelf: m.sender === 'user' ? 'flex-end' : 'flex-start',
                      maxWidth: '88%',
                      background: m.sender === 'user' ? 'var(--accent-soft)' : 'var(--bg-surface)',
                    }}
                  >
                    <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginBottom: 4 }}>
                      {m.sender === 'user' ? 'You' : 'AI Botanist'}
                    </div>
                    {m.image_path && (
                      <img src={m.image_path} alt="Attached plant" style={{ maxWidth: 220, borderRadius: 10, marginBottom: 6, display: 'block' }} />
                    )}
                    <div style={{ whiteSpace: 'pre-wrap', fontSize: '0.9rem' }}>{m.message}</div>
                  </Surface>
                ))
              )}
              {sending && <LoadingState label="AI Botanist is reviewing your question..." />}
            </div>

            {aiError && <div style={{ marginBottom: 10 }}><AlertBox variant="danger">{aiError}</AlertBox></div>}

            <form onSubmit={handleSend} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <textarea
                className="field-textarea"
                rows={2}
                placeholder="Ask a botanical question..."
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                required
              />
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center', justifyContent: 'space-between' }}>
                <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] || null)} />
                <button type="submit" className="btn btn-primary" disabled={sending}>
                  <Send size={15} /> Send
                </button>
              </div>
            </form>
          </Card>
        </div>
      )}

      {mode === 'expert' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <Card>
            <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Request Plant Expert Assistance</h2>
            {expError && <div style={{ marginBottom: 10 }}><AlertBox variant="danger">{expError}</AlertBox></div>}
            {expSuccess && <div style={{ marginBottom: 10 }}><AlertBox variant="success">{expSuccess}</AlertBox></div>}

            <form onSubmit={handleExpertSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <input className="field-input" placeholder="Subject" value={expSubject} onChange={(e) => setExpSubject(e.target.value)} required />
              <select className="field-select" value={expPlantId} onChange={(e) => setExpPlantId(e.target.value)}>
                <option value="">Optional: Link verified plant</option>
                {plants.map((p) => (
                  <option key={p.saved_plant_id} value={p.saved_plant_id}>
                    {p.nickname || p.common_name} ({p.scientific_name})
                  </option>
                ))}
              </select>
              <select className="field-select" value={expId} onChange={(e) => setExpId(e.target.value)}>
                <option value="">Any Available Registered Expert</option>
                {experts.map((ex) => (
                  <option key={ex.id} value={ex.id}>
                    {ex.full_name || ex.username} ({ex.expert_credentials || 'Verified Expert'})
                  </option>
                ))}
              </select>
              <textarea
                className="field-textarea"
                rows={3}
                placeholder="Describe your plant question in detail..."
                value={expQuestion}
                onChange={(e) => setExpQuestion(e.target.value)}
                required
              />
              <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setExpPhoto(e.target.files?.[0] || null)} />
              <button type="submit" className="btn btn-primary">Submit Expert Request</button>
            </form>
          </Card>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <Card>
              <h3 style={{ margin: '0 0 10px', fontSize: '1.05rem' }}>Registered Plant Experts</h3>
              {experts.length === 0 ? (
                <AlertBox variant="info">
                  No verified human plant expert accounts are currently registered on this server. Your submitted
                  requests will remain queued until a verified expert account joins.
                </AlertBox>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {experts.map((ex) => (
                    <Surface key={ex.id}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700 }}>
                        <ShieldCheck size={16} color="var(--status-success)" />
                        {ex.full_name || ex.username}
                      </div>
                      <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                        {ex.expert_credentials} {ex.expert_specialization && `• ${ex.expert_specialization}`}
                      </div>
                    </Surface>
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <h3 style={{ margin: '0 0 10px', fontSize: '1.05rem' }}>Your Assistance Requests ({requests.length})</h3>
              {requests.length === 0 ? (
                <Surface>No assistance requests submitted yet.</Surface>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {requests.map((r) => (
                    <Surface key={r.id}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <strong>{r.subject}</strong>
                        <span className={`tag-pill ${r.status === 'answered' ? 'success' : 'warning'}`}>{r.status}</span>
                      </div>
                      <p style={{ margin: '6px 0', fontSize: '0.86rem', color: 'var(--text-secondary)' }}>{r.question}</p>
                      {r.expert_response && (
                        <AlertBox variant="success" title={`Verified Expert Response (${r.expert_full_name || r.expert_username})`}>
                          {r.expert_response}
                        </AlertBox>
                      )}
                    </Surface>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  );
};
