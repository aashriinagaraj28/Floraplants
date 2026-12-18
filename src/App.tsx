import React, { useState } from 'react';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { Layout, NavSection } from './components/Layout';
import { LoadingState } from './components/UI';
import { ReminderNotifier } from './components/ReminderNotifier';
import { AuthPage } from './pages/AuthPage';
import { HomePage } from './pages/HomePage';
import { ScannerPage } from './pages/ScannerPage';
import { MyPlantsPage } from './pages/MyPlantsPage';
import { PlantCarePage } from './pages/PlantCarePage';
import { CommunityPage } from './pages/CommunityPage';
import { BotanistPage } from './pages/BotanistPage';
import { ProfilePage } from './pages/ProfilePage';
import { SharedPlantPage } from './pages/SharedPlantPage';

const AppContent: React.FC = () => {
  const { user, loading } = useAuth();
  const [section, setSection] = useState<NavSection>('home');
  const [shareToken, setShareToken] = useState<string | null>(() => {
    const params = new URLSearchParams(window.location.search);
    return params.get('share');
  });

  if (shareToken) {
    return (
      <SharedPlantPage
        shareToken={shareToken}
        onBack={() => {
          window.history.replaceState({}, '', '/');
          setShareToken(null);
        }}
      />
    );
  }

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <LoadingState label="Initializing Flora..." />
      </div>
    );
  }

  if (!user) {
    return <AuthPage />;
  }

  return (
    <Layout active={section} onNavigate={setSection}>
      <ReminderNotifier />
      {section === 'home' && <HomePage onNavigate={setSection} />}
      {section === 'scanner' && <ScannerPage onSavedPlant={() => setSection('my-plants')} />}
      {section === 'my-plants' && <MyPlantsPage onNavigate={setSection} />}
      {section === 'plant-care' && <PlantCarePage onNavigate={setSection} />}
      {section === 'community' && <CommunityPage />}
      {section === 'ai-botanist' && <BotanistPage />}
      {section === 'profile' && <ProfilePage onNavigate={setSection} />}
    </Layout>
  );
};

export function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <AppContent />
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
