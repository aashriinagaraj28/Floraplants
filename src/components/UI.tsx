import React from 'react';
import { AlertCircle, CheckCircle2, Info, Loader2 } from 'lucide-react';

export const Card: React.FC<{ children: React.ReactNode; className?: string; style?: React.CSSProperties }> = ({
  children,
  className = '',
  style,
}) => (
  <div className={`botanical-card ${className}`} style={style}>
    {children}
  </div>
);

export const Surface: React.FC<{ children: React.ReactNode; className?: string; style?: React.CSSProperties }> = ({
  children,
  className = '',
  style,
}) => (
  <div className={`botanical-surface ${className}`} style={style}>
    {children}
  </div>
);

export const AlertBox: React.FC<{
  variant?: 'info' | 'success' | 'warning' | 'danger';
  title?: string;
  children: React.ReactNode;
}> = ({ variant = 'info', title, children }) => {
  const Icon =
    variant === 'success' ? CheckCircle2 : variant === 'danger' || variant === 'warning' ? AlertCircle : Info;
  return (
    <div className={`alert-box ${variant}`} style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
      <Icon size={18} style={{ marginTop: 2, flexShrink: 0 }} />
      <div>
        {title && <div style={{ fontWeight: 600, marginBottom: 4 }}>{title}</div>}
        <div>{children}</div>
      </div>
    </div>
  );
};

export const LoadingState: React.FC<{ label?: string }> = ({ label = 'Processing...' }) => (
  <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: 20, color: 'var(--text-secondary)' }}>
    <Loader2 size={20} style={{ animation: 'spin 1s linear infinite' }} />
    <span>{label}</span>
    <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
  </div>
);

export const EmptyState: React.FC<{
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <Card style={{ textAlign: 'center', padding: '36px 24px' }}>
    {icon && <div className="circular-icon" style={{ margin: '0 auto 14px' }}>{icon}</div>}
    <h3 style={{ margin: '0 0 8px', fontSize: '1.08rem' }}>{title}</h3>
    {description && <p style={{ margin: '0 0 18px', color: 'var(--text-muted)', fontSize: '0.9rem' }}>{description}</p>}
    {action}
  </Card>
);
