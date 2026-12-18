import React, { useEffect, useState } from 'react';
import { ArrowLeft, ExternalLink } from 'lucide-react';
import { api } from '../services/api';
import { AlertBox, Card, LoadingState, Surface } from '../components/UI';

export const SharedPlantPage: React.FC<{ shareToken: string; onBack: () => void }> = ({ shareToken, onBack }) => {
  const [plant, setPlant] = useState<any>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<{ plant: any }>(`/api/shared/${shareToken}`)
      .then((r) => setPlant(r.plant))
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [shareToken]);

  return (
    <div style={{ maxWidth: 760, margin: '32px auto', padding: '0 16px' }}>
      <button type="button" className="btn btn-outline" onClick={onBack} style={{ marginBottom: 16 }}>
        <ArrowLeft size={16} /> Back to Flora
      </button>

      {loading && <LoadingState label="Loading verified plant profile..." />}
      {error && <AlertBox variant="danger">{error}</AlertBox>}
      {plant && (
        <Card>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, alignItems: 'center' }}>
            <img src={plant.image_url} alt={plant.common_name} style={{ width: 120, height: 120, objectFit: 'cover', borderRadius: 18 }} />
            <div>
              <span className="tag-pill success">Verified Botanical Profile</span>
              <h1 style={{ margin: '8px 0 2px', fontSize: '1.5rem' }}>{plant.common_name}</h1>
              <div style={{ fontStyle: 'italic', color: 'var(--accent-secondary)' }}>{plant.scientific_name}</div>
              <div style={{ fontSize: '0.86rem', color: 'var(--text-muted)', marginTop: 4 }}>
                Family: {plant.botanical_family} • Shared by @{plant.owner_username}
              </div>
            </div>
          </div>

          {plant.botanical_description && (
            <Surface style={{ marginTop: 16 }}>{plant.botanical_description}</Surface>
          )}
          {plant.usda_verified && plant.usda_record?.source_url && (
            <div style={{ marginTop: 12 }}>
              <a href={plant.usda_record.source_url} target="_blank" rel="noreferrer">
                USDA PLANTS Record ({plant.usda_symbol}) <ExternalLink size={13} />
              </a>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};
