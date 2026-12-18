import React, { useEffect, useRef, useState } from 'react';
import { BookmarkCheck, Camera, CheckCircle2, ExternalLink, RefreshCw, ShieldAlert, Upload } from 'lucide-react';
import { api, ApiError } from '../services/api';
import { AlertBox, Card, LoadingState, Surface } from '../components/UI';

export const ScannerPage: React.FC<{ onSavedPlant?: () => void }> = ({ onSavedPlant }) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<any>(null);
  const [scanError, setScanError] = useState('');
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState('');
  const [history, setHistory] = useState<any[]>([]);

  const loadHistory = () => {
    api.get<{ identifications: any[] }>('/api/identifications').then((r) => setHistory(r.identifications)).catch(() => {});
  };

  useEffect(() => {
    loadHistory();
    return () => stopCamera();
  }, []);

  const stopCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  const startCamera = async () => {
    setCameraError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Camera API unavailable in this browser context. Use Gallery Upload instead.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
      }, 50);
    } catch (err: any) {
      setCameraError(err.message || 'Unable to access camera permission.');
    }
  };

  const captureFromCamera = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        const file = new File([blob], `camera-scan-${Date.now()}.jpg`, { type: 'image/jpeg' });
        setSelectedFile(file);
        setPreviewUrl(URL.createObjectURL(file));
        setScanResult(null);
        setScanError('');
        setSavedNotice('');
        stopCamera();
      },
      'image/jpeg',
      0.92
    );
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    stopCamera();
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
    setScanResult(null);
    setScanError('');
    setSavedNotice('');
  };

  const handleScan = async () => {
    if (!selectedFile) return;
    setScanning(true);
    setScanError('');
    setScanResult(null);
    setSavedNotice('');
    try {
      const form = new FormData();
      form.append('image', selectedFile);
      const res = await api.post<any>('/api/scanner/identify', form);
      setScanResult(res);
      loadHistory();
    } catch (err: any) {
      if (err instanceof ApiError && err.data) {
        setScanResult(err.data);
      }
      setScanError(err.message || 'Plant validation failed.');
      loadHistory();
    } finally {
      setScanning(false);
    }
  };

  const handleSavePlant = async () => {
    if (!scanResult?.identification_id) return;
    setSaving(true);
    try {
      await api.post('/api/plants/save', { identification_id: scanResult.identification_id });
      setSavedNotice('Verified plant saved to My Plants.');
      if (onSavedPlant) onSavedPlant();
    } catch (err: any) {
      setScanError(err.message || 'Unable to save plant.');
    } finally {
      setSaving(false);
    }
  };

  const resetPhoto = () => {
    setSelectedFile(null);
    setPreviewUrl('');
    setScanResult(null);
    setScanError('');
    setSavedNotice('');
  };

  const ident = scanResult?.identification;
  const usda = scanResult?.usda_verification;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Real Plant Scanner & Botanical Verification</h1>
          <p className="page-subtitle">
            Central computer-vision authenticity check + species identification + USDA PLANTS verification.
          </p>
        </div>
      </div>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <Card>
          <h2 style={{ margin: '0 0 10px', fontSize: '1.08rem' }}>Capture or Upload Living Plant</h2>
          <p style={{ margin: '0 0 14px', fontSize: '0.86rem', color: 'var(--text-muted)' }}>
            Frame a clear leaf, flower, or entire living plant in natural lighting. Artificial plants, printed fabrics,
            screens, books, and unrelated objects are automatically rejected.
          </p>

          <div className="scanner-frame-overlay" style={{ marginBottom: 16 }}>
            <div className="scanner-corner" style={{ top: 12, left: 12, borderWidth: '3px 0 0 3px' }} />
            <div className="scanner-corner" style={{ top: 12, right: 12, borderWidth: '3px 3px 0 0' }} />
            <div className="scanner-corner" style={{ bottom: 12, left: 12, borderWidth: '0 0 3px 3px' }} />
            <div className="scanner-corner" style={{ bottom: 12, right: 12, borderWidth: '0 3px 3px 0' }} />

            {cameraActive ? (
              <video ref={videoRef} autoPlay playsInline style={{ width: '100%', maxHeight: 340, objectFit: 'cover' }} />
            ) : previewUrl ? (
              <img src={previewUrl} alt="Selected plant preview" style={{ width: '100%', maxHeight: 340, objectFit: 'contain' }} />
            ) : (
              <div style={{ padding: 28, textAlign: 'center', color: 'var(--text-muted)' }}>
                <Camera size={36} style={{ marginBottom: 10, color: 'var(--accent-secondary)' }} />
                <div style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>Botanical Scanning Frame</div>
                <div style={{ fontSize: '0.82rem', marginTop: 4 }}>
                  Place a genuine living leaf, flower, or plant inside the frame
                </div>
              </div>
            )}
          </div>

          {cameraError && (
            <div style={{ marginBottom: 12 }}>
              <AlertBox variant="warning">{cameraError}</AlertBox>
            </div>
          )}

          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={handleFileChange}
            style={{ display: 'none' }}
          />

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
            {!cameraActive ? (
              <button type="button" className="btn btn-outline" onClick={startCamera}>
                <Camera size={16} /> Use Camera
              </button>
            ) : (
              <>
                <button type="button" className="btn btn-primary" onClick={captureFromCamera}>
                  <Camera size={16} /> Capture Photo
                </button>
                <button type="button" className="btn btn-outline" onClick={stopCamera}>
                  Cancel Camera
                </button>
              </>
            )}

            <button type="button" className="btn btn-outline" onClick={() => fileInputRef.current?.click()}>
              <Upload size={16} /> Upload from Gallery
            </button>

            {previewUrl && (
              <>
                <button type="button" className="btn btn-outline" onClick={resetPhoto}>
                  <RefreshCw size={16} /> Retake
                </button>
                <button type="button" className="btn btn-primary" onClick={handleScan} disabled={scanning}>
                  {scanning ? 'Validating & Identifying...' : 'Validate & Identify Plant'}
                </button>
              </>
            )}
          </div>
        </Card>

        <Card>
          <h2 style={{ margin: '0 0 12px', fontSize: '1.08rem' }}>Validation & Identification Result</h2>
          {scanning && <LoadingState label="Running CV authenticity checks, AI vision, and USDA PLANTS lookup..." />}

          {!scanning && !scanResult && !scanError && (
            <Surface>
              <div style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>
                Upload or capture a photograph to run the central <code>PlantValidationService</code> pipeline.
              </div>
            </Surface>
          )}

          {scanError && (
            <div style={{ marginBottom: 14 }}>
              <AlertBox
                variant={scanResult?.status === 'VALID_REAL_PLANT' ? 'warning' : 'danger'}
                title={scanResult?.status ? `Validation Status: ${scanResult.status}` : 'Validation Failed'}
              >
                {scanError}
              </AlertBox>
            </div>
          )}

          {scanResult && scanResult.status === 'VALIDATED_AND_IDENTIFIED' && ident && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
              <AlertBox variant="success" title="Genuine Living Plant Validated">
                Passed computer-vision authenticity checks and species identification confidence threshold.
              </AlertBox>

              <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
                <img
                  src={scanResult.image_url}
                  alt={ident.common_name}
                  style={{ width: 88, height: 88, objectFit: 'cover', borderRadius: 16 }}
                />
                <div>
                  <h3 style={{ margin: 0, fontSize: '1.25rem' }}>{ident.common_name}</h3>
                  <div style={{ fontStyle: 'italic', color: 'var(--accent-secondary)', marginTop: 2 }}>
                    {ident.scientific_name}
                  </div>
                  <div style={{ fontSize: '0.85rem', color: 'var(--text-muted)', marginTop: 4 }}>
                    Family: {ident.botanical_family} • Confidence: {Math.round((ident.confidence || 0) * 100)}%
                  </div>
                </div>
              </div>

              {ident.botanical_description && (
                <Surface>
                  <div style={{ fontWeight: 600, fontSize: '0.85rem', marginBottom: 4 }}>Botanical Description</div>
                  <div style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{ident.botanical_description}</div>
                </Surface>
              )}

              <Surface>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                  <span style={{ fontWeight: 600, fontSize: '0.88rem' }}>USDA PLANTS Database Verification</span>
                  <span className={`tag-pill ${usda?.usda_verified ? 'success' : 'warning'}`}>
                    {usda?.usda_verified ? 'USDA Verified' : 'Unavailable'}
                  </span>
                </div>
                <div style={{ fontSize: '0.84rem', color: 'var(--text-secondary)' }}>{usda?.status_note}</div>
                {usda?.usda_verified && (
                  <div style={{ marginTop: 8, fontSize: '0.82rem', color: 'var(--text-muted)' }}>
                    Symbol: <strong>{usda.symbol}</strong> • Accepted: <em>{usda.scientific_name}</em>{' '}
                    {usda.source_url && (
                      <a href={usda.source_url} target="_blank" rel="noreferrer" style={{ marginLeft: 8 }}>
                        USDA Profile <ExternalLink size={12} style={{ verticalAlign: 'middle' }} />
                      </a>
                    )}
                  </div>
                )}
              </Surface>

              {savedNotice && <AlertBox variant="success">{savedNotice}</AlertBox>}

              <button type="button" className="btn btn-primary" onClick={handleSavePlant} disabled={saving}>
                <BookmarkCheck size={17} /> {saving ? 'Saving...' : 'Save to My Plants'}
              </button>
            </div>
          )}

          {scanResult?.cv_metrics && (
            <Surface style={{ marginTop: 14 }}>
              <div style={{ fontSize: '0.8rem', fontWeight: 600, marginBottom: 6, color: 'var(--text-muted)' }}>
                Computer-Vision Forensics Telemetry
              </div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6 }}>
                <span>Stage: {scanResult.cv_metrics.cv_stage}</span>
                <span>Sharpness: {scanResult.cv_metrics.laplacian_variance}</span>
                <span>Botanical Ratio: {scanResult.cv_metrics.botanical_ratio ?? '-'}</span>
                <span>FFT Grid Z: {scanResult.cv_metrics.fft_max_z ?? '-'}</span>
              </div>
            </Surface>
          )}
        </Card>
      </div>

      <h2 style={{ margin: '26px 0 12px', fontSize: '1.15rem' }}>Recent Identification Attempts</h2>
      <div className="grid-3">
        {history.slice(0, 6).map((h) => (
          <Card key={h.id} style={{ padding: 14 }}>
            <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
              <img
                src={h.image_url}
                alt={h.common_name || h.validation_status}
                style={{ width: 54, height: 54, objectFit: 'cover', borderRadius: 12 }}
              />
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 600, fontSize: '0.9rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {h.common_name || h.validation_status}
                </div>
                <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                  {h.scientific_name || h.validation_message}
                </div>
                <span
                  className={`tag-pill ${
                    h.validation_status === 'VALIDATED_AND_IDENTIFIED' ? 'success' : 'danger'
                  }`}
                  style={{ marginTop: 4, fontSize: '0.7rem' }}
                >
                  {h.validation_status === 'VALIDATED_AND_IDENTIFIED' ? (
                    <CheckCircle2 size={11} />
                  ) : (
                    <ShieldAlert size={11} />
                  )}
                  {h.validation_status}
                </span>
              </div>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
};
