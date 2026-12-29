import { Route, Routes } from 'react-router-dom';
import { AuthProvider } from './auth.jsx';
import Navbar from './components/Navbar.jsx';
import TournamentList from './pages/TournamentList.jsx';
import NewTournament from './pages/NewTournament.jsx';
import Import from './pages/Import.jsx';
import Tournament from './pages/Tournament.jsx';
import Standings from './pages/Standings.jsx';
import Players from './pages/Players.jsx';
import Draw from './pages/Draw.jsx';
import Scoring from './pages/Scoring.jsx';
import Rounds from './pages/Rounds.jsx';
import PlayerPage from './pages/PlayerPage.jsx';
import Settings from './pages/Settings.jsx';

function NotFound() {
  return (
    <>
      <h1>Page not found</h1>
      <p>There is nothing here.</p>
    </>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Navbar />
      <main className="container pb-5">
        <Routes>
          <Route path="/" element={<TournamentList />} />
          <Route path="/new" element={<NewTournament />} />
          <Route path="/import" element={<Import />} />
          <Route path="/tournament/:slug" element={<Tournament />}>
            <Route index element={<Standings />} />
            <Route path="scoring" element={<Scoring />} />
            <Route path="draw" element={<Draw />} />
            <Route path="rounds" element={<Rounds />} />
            <Route path="players" element={<Players />} />
            <Route path="player/:id" element={<PlayerPage />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<NotFound />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
    </AuthProvider>
  );
}
