import { useState } from 'react';
import {
  getOperatorSession,
  logoutOperator,
  type OperatorSession,
} from '../services/operatorBackend';
import { OperatorDashboard } from './OperatorDashboard';
import { OperatorLogin } from './OperatorLogin';

export function OperatorPortal() {
  const [session, setSession] = useState<OperatorSession | null>(() => getOperatorSession());

  if (!session) {
    return <OperatorLogin onSuccess={setSession} />;
  }

  const handleLogout = () => {
    logoutOperator();
    setSession(null);
  };

  return <OperatorDashboard session={session} onLogout={handleLogout} />;
}
