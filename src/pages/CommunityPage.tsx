import React, { useEffect, useState } from 'react';
import { Flag, Heart, MessageSquare, Plus, Search, Users } from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, Card, EmptyState, LoadingState, Surface } from '../components/UI';

export const CommunityPage: React.FC = () => {
  const [posts, setPosts] = useState<any[]>([]);
  const [groups, setGroups] = useState<any[]>([]);
  const [tab, setTab] = useState<'all' | 'trending' | 'unanswered'>('all');
  const [search, setSearch] = useState('');
  const [selectedGroup, setSelectedGroup] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  // Create post form
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [postType, setPostType] = useState<'discussion' | 'question' | 'showcase'>('discussion');
  const [groupId, setGroupId] = useState('');
  const [photo, setPhoto] = useState<File | null>(null);
  const [postError, setPostError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Create group form
  const [gName, setGName] = useState('');
  const [gDesc, setGDesc] = useState('');

  // Comments & profile modal
  const [commentText, setCommentText] = useState<Record<number, string>>({});
  const [profileModal, setProfileModal] = useState<any>(null);

  const loadCommunity = async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams({ tab });
      if (search.trim()) qs.set('q', search.trim());
      if (selectedGroup) qs.set('group_id', String(selectedGroup));
      const [pRes, gRes] = await Promise.all([
        api.get<{ posts: any[] }>(`/api/community/posts?${qs.toString()}`),
        api.get<{ groups: any[] }>('/api/community/groups'),
      ]);
      setPosts(pRes.posts);
      setGroups(gRes.groups);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadCommunity();
  }, [tab, selectedGroup]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadCommunity();
  };

  const handleCreatePost = async (e: React.FormEvent) => {
    e.preventDefault();
    setPostError('');
    setSubmitting(true);
    try {
      const form = new FormData();
      form.append('title', title);
      form.append('body', body);
      form.append('post_type', postType);
      if (groupId) form.append('group_id', groupId);
      if (photo) form.append('image', photo);
      await api.post('/api/community/posts', form);
      setTitle('');
      setBody('');
      setPhoto(null);
      await loadCommunity();
    } catch (err: any) {
      setPostError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleLike = async (postId: number) => {
    const res = await api.post<{ liked: boolean; likes_count: number }>(`/api/community/posts/${postId}/like`, {});
    setPosts((prev) =>
      prev.map((p) => (p.id === postId ? { ...p, liked_by_me: res.liked ? 1 : 0, likes_count: res.likes_count } : p))
    );
  };

  const handleAddComment = async (postId: number) => {
    const text = (commentText[postId] || '').trim();
    if (!text) return;
    await api.post(`/api/community/posts/${postId}/comments`, { body: text });
    setCommentText((prev) => ({ ...prev, [postId]: '' }));
    loadCommunity();
  };

  const handleReport = async (postId: number) => {
    const reason = window.prompt('Describe why you are reporting this post:');
    if (!reason) return;
    await api.post('/api/community/report', { post_id: postId, reason });
    window.alert('Thank you. Your report has been recorded.');
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!gName.trim() || !gDesc.trim()) return;
    await api.post('/api/community/groups', { name: gName, description: gDesc });
    setGName('');
    setGDesc('');
    loadCommunity();
  };

  const handleJoinGroup = async (gid: number) => {
    await api.post(`/api/community/groups/${gid}/join`, {});
    loadCommunity();
  };

  const openUserProfile = async (uid: number) => {
    const res = await api.get<any>(`/api/community/users/${uid}`);
    setProfileModal(res);
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Plant Community</h1>
          <p className="page-subtitle">
            Genuine user posts, plant questions, and groups. Photos are verified through PlantValidationService.
          </p>
        </div>
      </div>

      <div className="grid-2" style={{ alignItems: 'start', marginBottom: 20 }}>
        <Card>
          <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Create Post</h2>
          {postError && <div style={{ marginBottom: 10 }}><AlertBox variant="danger">{postError}</AlertBox></div>}
          <form onSubmit={handleCreatePost} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input className="field-input" placeholder="Post title" value={title} onChange={(e) => setTitle(e.target.value)} required />
            <div className="grid-2">
              <select className="field-select" value={postType} onChange={(e) => setPostType(e.target.value as any)}>
                <option value="discussion">Discussion</option>
                <option value="question">Question</option>
                <option value="showcase">Plant Showcase</option>
              </select>
              <select className="field-select" value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                <option value="">General Community</option>
                {groups.map((g) => (
                  <option key={g.id} value={g.id}>{g.name}</option>
                ))}
              </select>
            </div>
            <textarea className="field-textarea" rows={3} placeholder="Share genuine botanical observations or ask a question..." value={body} onChange={(e) => setBody(e.target.value)} required />
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
              <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setPhoto(e.target.files?.[0] || null)} />
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                <Plus size={16} /> {submitting ? 'Validating & Posting...' : 'Publish Post'}
              </button>
            </div>
          </form>
        </Card>

        <Card>
          <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Plant Groups</h2>
          <form onSubmit={handleCreateGroup} style={{ display: 'flex', gap: 8, marginBottom: 12, flexWrap: 'wrap' }}>
            <input className="field-input" style={{ flex: 1, minWidth: 140 }} placeholder="New group name" value={gName} onChange={(e) => setGName(e.target.value)} />
            <input className="field-input" style={{ flex: 1, minWidth: 160 }} placeholder="Description" value={gDesc} onChange={(e) => setGDesc(e.target.value)} />
            <button type="submit" className="btn btn-outline">Create</button>
          </form>
          {groups.length === 0 ? (
            <Surface>No groups created yet. Start the first botanical group above.</Surface>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {groups.map((g) => (
                <Surface key={g.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10 }}>
                  <div>
                    <div style={{ fontWeight: 700, cursor: 'pointer' }} onClick={() => setSelectedGroup(selectedGroup === g.id ? null : g.id)}>
                      {g.name} {selectedGroup === g.id && '(Filtered)'}
                    </div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>
                      {g.description} • {g.member_count} member(s)
                    </div>
                  </div>
                  <button type="button" className="pill-tab" onClick={() => handleJoinGroup(g.id)}>
                    {g.joined ? 'Joined' : 'Join'}
                  </button>
                </Surface>
              ))}
            </div>
          )}
        </Card>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div className="pill-tabs">
          <button type="button" className={`pill-tab ${tab === 'all' ? 'active' : ''}`} onClick={() => setTab('all')}>All Posts</button>
          <button type="button" className={`pill-tab ${tab === 'trending' ? 'active' : ''}`} onClick={() => setTab('trending')}>Trending</button>
          <button type="button" className={`pill-tab ${tab === 'unanswered' ? 'active' : ''}`} onClick={() => setTab('unanswered')}>Unanswered Questions</button>
        </div>

        <form onSubmit={handleSearch} style={{ display: 'flex', gap: 8 }}>
          <input className="field-input" style={{ width: 220 }} placeholder="Search posts..." value={search} onChange={(e) => setSearch(e.target.value)} />
          <button type="submit" className="btn btn-outline"><Search size={16} /></button>
        </form>
      </div>

      {loading ? (
        <LoadingState label="Loading community feed..." />
      ) : posts.length === 0 ? (
        <EmptyState
          icon={<Users size={22} />}
          title="No community posts yet"
          description="Be the first member to start a botanical discussion or share a verified plant photograph."
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {posts.map((p) => (
            <Card key={p.id}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
                <div>
                  <h3 style={{ margin: '0 0 4px' }}>{p.title}</h3>
                  <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                    By{' '}
                    <button
                      type="button"
                      onClick={() => openUserProfile(p.user_id)}
                      style={{ background: 'none', border: 'none', color: 'var(--accent-secondary)', cursor: 'pointer', padding: 0, fontWeight: 600 }}
                    >
                      @{p.username}
                    </button>{' '}
                    • {p.created_at} {p.group_name && `• ${p.group_name}`}
                  </div>
                </div>
                <span className="tag-pill">{p.post_type}</span>
              </div>

              {p.image_path && (
                <img
                  src={p.image_path}
                  alt={p.title}
                  style={{ width: '100%', maxHeight: 320, objectFit: 'cover', borderRadius: 16, marginTop: 12 }}
                />
              )}

              <p style={{ margin: '12px 0', color: 'var(--text-secondary)', lineHeight: 1.5 }}>{p.body}</p>

              <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 12 }}>
                <button type="button" className="pill-tab" onClick={() => handleLike(p.id)}>
                  <Heart size={14} style={{ marginRight: 5, verticalAlign: 'middle' }} /> {p.likes_count}
                </button>
                <span className="pill-tab">
                  <MessageSquare size={14} style={{ marginRight: 5, verticalAlign: 'middle' }} /> {p.comments_count}
                </span>
                <button type="button" className="pill-tab" onClick={() => handleReport(p.id)}>
                  <Flag size={13} style={{ marginRight: 5, verticalAlign: 'middle' }} /> Report
                </button>
              </div>

              {p.comments?.length > 0 && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 10 }}>
                  {p.comments.map((c: any) => (
                    <Surface key={c.id} style={{ padding: '10px 12px' }}>
                      <strong style={{ fontSize: '0.84rem' }}>@{c.username}:</strong>{' '}
                      <span style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{c.body}</span>
                    </Surface>
                  ))}
                </div>
              )}

              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  className="field-input"
                  placeholder="Write a reply..."
                  value={commentText[p.id] || ''}
                  onChange={(e) => setCommentText((prev) => ({ ...prev, [p.id]: e.target.value }))}
                />
                <button type="button" className="btn btn-outline" onClick={() => handleAddComment(p.id)}>
                  Reply
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {profileModal && (
        <div className="modal-backdrop" onClick={() => setProfileModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3 style={{ marginTop: 0 }}>@{profileModal.profile.username}</h3>
            {profileModal.profile.private ? (
              <p>This user has set their profile to private.</p>
            ) : (
              <>
                <p style={{ color: 'var(--text-secondary)' }}>{profileModal.profile.bio || 'No bio provided.'}</p>
                <div style={{ fontWeight: 600, marginBottom: 8 }}>Shared Posts ({profileModal.posts.length})</div>
                {profileModal.posts.map((sp: any) => (
                  <Surface key={sp.id} style={{ marginBottom: 8 }}>
                    <strong>{sp.title}</strong>
                    <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>{sp.created_at}</div>
                  </Surface>
                ))}
              </>
            )}
            <button type="button" className="btn btn-outline" onClick={() => setProfileModal(null)} style={{ marginTop: 10 }}>
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
