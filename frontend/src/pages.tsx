import { BookOpen, ArrowUpRight, History, LayoutDashboard, LogOut, MessageSquare, Settings2, FileText } from 'lucide-react';
import { useState, type FormEvent, type ReactNode } from 'react';
import { createUserWithEmailAndPassword, signInWithEmailAndPassword, signOut } from 'firebase/auth';
import { Link, NavLink, Navigate, Outlet, Route, Routes, useOutletContext, useParams } from 'react-router-dom';
import { api, type Course, type CourseDocument, type Identity, type Question } from './api';
import { auth } from './firebase';
import { SessionGate, useData, useIdentity, useStudent } from './session';

function Brand() {
  return <div className="brand"><span className="brand-icon"><BookOpen size={20} /></span><span>Course Assistant<small>Egyptian Chinese University</small></span></div>;
}

function AuthPage({ register = false }: { register?: boolean }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!auth || busy) return;
    setBusy(true);
    setError('');
    const values = new FormData(event.currentTarget);
    const email = String(values.get('email')).trim();
    const password = String(values.get('password'));
    try {
      if (register) await createUserWithEmailAndPassword(auth, email, password);
      else await signInWithEmailAndPassword(auth, email, password);
    } catch (cause) {
      const code = (cause as { code?: string })?.code;
      if (code === 'auth/network-request-failed') setError('Could not reach the sign-in service. Check your connection and try again.');
      else if (code === 'auth/too-many-requests') setError('Too many attempts. Please wait and try again.');
      else if (register) setError('Could not create this account. Check your details or try signing in.');
      else setError('Could not sign in. Check your email and password.');
    } finally {
      setBusy(false);
    }
  }
  return <main className="auth-layout">
    <section className="auth-panel">
      <Brand />
      <div className="auth-form">
        <h1>{register ? 'Create your account' : 'Welcome back'}</h1>
        <p>{register ? 'Register to open your course workspace.' : 'Sign in to open your course workspace.'}</p>
        <form onSubmit={submit}>
          <label>Email address<input name="email" type="email" autoComplete="email" placeholder="you@example.com" required /></label>
          <label>Password<input name="password" type="password" autoComplete={register ? 'new-password' : 'current-password'} minLength={register ? 8 : undefined} required /></label>
          {register && <small>Use at least 8 characters.</small>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="button" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
        </form>
        <p>{register ? 'Already registered?' : 'New here?'} <Link to={register ? '/login' : '/register'}>{register ? 'Sign in' : 'Create an account'}</Link></p>
      </div>
    </section>
    <aside className="auth-aside"><BookOpen size={44} strokeWidth={1.25} /><h2>Study from your course materials.</h2><p>Find your courses and revisit your questions in one place.</p></aside>
  </main>;
}

function Feedback({ error, retry }: { error?: string; retry: () => void }) {
  if (!error) return <p role="status">Loading…</p>;
  return <div className="notice"><p className="error" role="alert">{error}</p><button className="button secondary" onClick={retry}>Retry</button></div>;
}

function Workspace() {
  const identity = useIdentity();
  const [logoutError, setLogoutError] = useState(false);
  if (!identity.data) return <main className="standalone"><Feedback {...identity} /><button className="button secondary" onClick={() => { if (auth) void signOut(auth).catch(() => setLogoutError(true)); }}>Sign out</button>{logoutError && <p role="alert">Could not sign out. Try again.</p>}</main>;
  const student = identity.data;
  return <div className="workspace">
    <aside className="sidebar">
      <Brand />
      <nav aria-label="Workspace">
        <NavLink end to="/"><LayoutDashboard size={18} /> Overview</NavLink>
        <NavLink to="/courses"><BookOpen size={18} /> Courses</NavLink>
        <NavLink to="/history"><History size={18} /> History</NavLink>
        {student.admin && <NavLink to="/admin"><Settings2 size={18} /> Administration</NavLink>}
      </nav>
      <div className="account"><strong>{student.email ?? 'Signed in'}</strong><button onClick={() => { if (auth) void signOut(auth).catch(() => setLogoutError(true)); }}><LogOut size={16} /> Sign out</button>{logoutError && <p role="alert">Could not sign out. Try again.</p>}</div>
    </aside>
    <main className="main"><Outlet context={student} /></main>
  </div>;
}

function Heading({ title, children }: { title: string; children?: ReactNode }) {
  return <header className="heading"><h1>{title}</h1>{children && <p>{children}</p>}</header>;
}

function Overview() {
  return <>
    <div className="hero"><Heading title="Your study workspace">Choose a course to open its workspace or revisit your saved questions.</Heading><Link className="button" to="/courses">Browse courses <ArrowUpRight size={17} /></Link></div>
    <div className="cards"><Link className="card" to="/courses"><BookOpen /><h2>Courses</h2><p>Find the workspace for your class.</p></Link><Link className="card" to="/history"><History /><h2>Question history</h2><p>Revisit answers and their source references.</p></Link></div>
  </>;
}

function Courses({ admin = false }: { admin?: boolean }) {
  const result = useData<Course[]>('/courses');
  return <>
    <Heading title={admin ? 'Administration' : 'Courses'}>{admin ? 'Choose a course to view its document inventory.' : 'Choose a course to open its study workspace.'}</Heading>
    {!result.data ? <Feedback {...result} /> : result.data.length ? <div className="cards">
      {result.data.map((course) => <Link className="card" key={course.id} to={admin ? `/admin/courses/${course.id}` : `/courses/${course.id}`}>
        <span className="course-code">{course.code}</span><h2>{course.title}</h2><p>{course.description}</p><ArrowUpRight size={18} />
      </Link>)}
    </div> : <p className="notice">No courses are available yet.</p>}
  </>;
}

function Chat() {
  const id = encodeURIComponent(useParams().id ?? '');
  return <CourseChat key={id} id={id} />;
}

function CourseChat({ id }: { id: string }) {
  const student = useStudent();
  const result = useData<Course>(`/courses/${id}`);
  const [question, setQuestion] = useState('');
  const [answers, setAnswers] = useState<Question[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || question.trim().length < 3) return;
    setBusy(true);
    setError('');
    try {
      const answer = await api<Question>(student, `/courses/${id}/questions`, undefined, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question }),
      });
      setAnswers((previous) => [...previous, answer]);
      setQuestion('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not send your question.');
    } finally {
      setBusy(false);
    }
  }
  return <>
    <Link className="back-link" to="/courses">All courses</Link>
    {!result.data ? <Feedback {...result} /> : <>
      <Heading title={result.data.title}>{result.data.code}</Heading>
      <section className="notice"><MessageSquare size={24} /><h2>Course chat</h2>
        <p>Ask a question about the PDFs for this course.</p>
        <form className="stack" onSubmit={ask}>
          <label htmlFor="question">Your question</label>
          <textarea id="question" value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} maxLength={1500} required disabled={busy} />
          {error && <p className="error" role="alert">{error}</p>}
          <button className="button" disabled={busy || question.trim().length < 3}>{busy ? 'Searching course PDFs…' : 'Ask question'}</button>
        </form>
      </section>
      <div className="history-list chat-results" aria-live="polite">{answers.map((entry) => <Answer key={entry.id} entry={entry} />)}</div>
    </>}
  </>;
}

function Answer({ entry }: { entry: Question }) {
  return <article className="notice">
    <time dateTime={entry.timestamp}>{new Date(entry.timestamp).toLocaleString()}</time>
    <h2>{entry.question}</h2><p className="answer">{entry.answer}</p>
    {entry.sources.length > 0 && <ul>{entry.sources.map((source, index) => <li key={`${source.document_id}-${source.page}-${index}`}>
      {source.citation ? `[${source.citation}] ` : ''}{source.filename}, p. {source.page}
    </li>)}</ul>}
  </article>;
}

function QuestionHistory() {
  const result = useData<Question[]>('/history');
  return <>
    <Heading title="Question history">Review your saved course questions and answers.</Heading>
    {!result.data ? <Feedback {...result} /> : result.data.length ? <div className="history-list">{result.data.map((entry) => <Answer key={entry.id} entry={entry} />)}</div> : <p className="notice">You have no saved questions yet.</p>}
  </>;
}

function AdminOnly({ children }: { children: ReactNode }) {
  const student = useOutletContext<Identity>();
  if (!student.admin) return <Heading title="Access restricted">This page is available to course administrators.</Heading>;
  return children;
}

function Documents() {
  const id = encodeURIComponent(useParams().id ?? '');
  return <DocumentInventory key={id} id={id} />;
}

function DocumentInventory({ id }: { id: string }) {
  const student = useStudent();
  const path = `/admin/courses/${id}/documents`;
  const result = useData<CourseDocument[]>(path);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  async function changeDocument(run: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError('');
    setMessage('');
    try {
      await run();
      setMessage(success);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The document could not be updated.');
    } finally {
      result.retry();
      setBusy(false);
    }
  }
  function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get('pdf');
    if (!(file instanceof File) || !file.size || busy) return;
    if (file.size > 8 * 1024 * 1024) {
      setError('Choose a PDF of 8 MB or less.');
      return;
    }
    void changeDocument(async () => {
      await api<CourseDocument>(student, `${path}?filename=${encodeURIComponent(file.name)}`, undefined, {
        method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: file,
      });
      form.reset();
    }, 'PDF indexed.');
  }
  return <>
    <Link className="back-link" to="/admin">Administration</Link>
    <Heading title="Course documents">View the PDFs associated with this course.</Heading>
    <form className="notice stack" onSubmit={upload}>
      <label htmlFor="pdf">Upload a searchable PDF</label>
      <input id="pdf" name="pdf" type="file" accept=".pdf,application/pdf" required disabled={busy} />
      <small>Up to 8 MB and 40 pages.</small>
      <button className="button" disabled={busy}>Upload PDF</button>
      {busy && <p role="status">Updating course documents…</p>}
      {message && <p role="status">{message}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </form>
    {!result.data ? <Feedback {...result} /> : result.data.length ? <ul className="notice document-list chat-results">{result.data.map((doc) => <li key={doc.id}>
      <FileText size={18} /><strong>{doc.filename}</strong><span>{doc.status}{doc.page_count === null ? '' : ` · ${doc.page_count} pages`}</span>
      <button className="button secondary" disabled={busy} aria-label={`Remove ${doc.filename}`} onClick={() => {
        if (window.confirm(`Remove "${doc.filename}" from this course?`)) void changeDocument(
          () => api<void>(student, `${path}/${doc.id}`, undefined, { method: 'DELETE' }), 'PDF removed.',
        );
      }}>Remove</button>
    </li>)}</ul> : <p className="notice chat-results">No documents have been added.</p>}
  </>;
}

function Administration() {
  const usage = useData<{ questions: number }>('/admin/usage');
  return <><Courses admin /><section className="notice chat-results"><h2>Usage</h2>
    {usage.data ? <p>Questions saved: {usage.data.questions}</p> : <Feedback {...usage} />}
  </section></>;
}

export function App() {
  return <SessionGate signedOut={<Routes>
    <Route path="/login" element={<AuthPage key="login" />} />
    <Route path="/register" element={<AuthPage key="register" register />} />
    <Route path="*" element={<Navigate to="/login" replace />} />
  </Routes>} signedIn={<Routes>
    <Route element={<Workspace />}>
      <Route index element={<Overview />} />
      <Route path="courses" element={<Courses />} />
      <Route path="courses/:id" element={<Chat />} />
      <Route path="history" element={<QuestionHistory />} />
      <Route path="admin" element={<AdminOnly><Administration /></AdminOnly>} />
      <Route path="admin/courses/:id" element={<AdminOnly><Documents /></AdminOnly>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Route>
  </Routes>} />;
}
