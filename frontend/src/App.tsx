import { BrowserRouter } from 'react-router-dom';
import AppRouter from './router/AppRouter';
import AuthInitializer from './modules/auth/components/AuthInitializer';

function App() {
  return (
    <BrowserRouter>
      <AuthInitializer>
        <AppRouter />
      </AuthInitializer>
    </BrowserRouter>
  );
}

export default App;
