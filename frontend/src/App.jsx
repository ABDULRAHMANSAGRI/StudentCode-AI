
import { useEffect, useRef, useState } from "react";
import {
  Activity, BookOpen, Bot, ChevronDown, Code2, Copy, Download, GraduationCap,
  Menu, MessageSquare, Moon, Plus, Send, Sparkles, Sun, Trash2, X
} from "lucide-react";

const STORAGE_KEY = "studentcode-ai-history";

const starters = [
  ["Explain code", "Understand code line by line", "Explain this Python code from the basics, line by line. Include a simple example."],
  ["Debug an error", "Find the cause and fix it", "Help me debug this Python error. Explain why it happens, identify the exact issue, and show corrected code."],
  ["Learn a concept", "Beginner-friendly explanations", "Teach me a Python concept from zero with an analogy, example, and a short practice question."],
  ["Practical preparation", "Prepare for lab and viva", "Help me prepare for a Python/Django practical. Explain the steps, code, expected output, and viva questions."]
];

const makeId = () => `${Date.now()}-${Math.random().toString(16).slice(2)}`;
const createChat = () => ({ id: makeId(), title: "New chat", messages: [] });

function loadChats() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    return [];
  }
}

function Answer({ text }) {
  const lines = String(text || "").replace(/\r/g, "").split("\n");
  const parts = [];
  let listItems = [];
  let codeLines = [];
  let insideCode = false;

  const flushList = () => {
    if (listItems.length) {
      parts.push(
        <ul key={`list-${parts.length}`}>
          {listItems.map((item, index) => <li key={index}>{item}</li>)}
        </ul>
      );
      listItems = [];
    }
  };

  const flushCode = () => {
    if (codeLines.length) {
      parts.push(
        <pre key={`code-${parts.length}`}><code>{codeLines.join("\n")}</code></pre>
      );
      codeLines = [];
    }
  };

  lines.forEach((line, index) => {
    if (line.trim().startsWith("```")) {
      flushList();
      if (insideCode) {
        insideCode = false;
        flushCode();
      } else {
        insideCode = true;
      }
      return;
    }

    if (insideCode) {
      codeLines.push(line);
      return;
    }

    const bullet = line.match(/^\s*(?:[-*]|\d+[.)])\s+(.*)$/);
    if (bullet) {
      listItems.push(bullet[1]);
      return;
    }

    flushList();

    if (!line.trim()) {
      parts.push(<div className="space" key={`space-${index}`} />);
    } else if (/^#{1,3}\s/.test(line)) {
      parts.push(<h3 key={index}>{line.replace(/^#{1,3}\s/, "")}</h3>);
    } else {
      parts.push(<p key={index}>{line}</p>);
    }
  });

  flushList();
  if (insideCode) flushCode();

  return <div className="answer">{parts}</div>;
}

export default function App() {
  const [chats, setChats] = useState(loadChats);
  const [active, setActive] = useState(() => loadChats()[0]?.id || null);
  const [message, setMessage] = useState("");
  const [code, setCode] = useState("");
  const [showCode, setShowCode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [online, setOnline] = useState(false);
  const [dark, setDark] = useState(true);
  const [mobile, setMobile] = useState(false);
  const [error, setError] = useState("");

  const inputRef = useRef(null);
  const bottomRef = useRef(null);
  const activeChat = chats.find((item) => item.id === active) || null;

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(chats));
    } catch (storageError) {
      console.warn("Could not save chat history:", storageError);
    }
  }, [chats]);

  useEffect(() => {
    let cancelled = false;

    async function checkBackend() {
      try {
        const response = await fetch("/api/health/");
        if (!response.ok) throw new Error("Backend health check failed");
        await response.json();
        if (!cancelled) setOnline(true);
      } catch {
        if (!cancelled) setOnline(false);
      }
    }

    checkBackend();

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [activeChat?.messages, busy]);

  function startNewChat() {
    const nextChat = createChat();
    setChats((previous) => [nextChat, ...previous]);
    setActive(nextChat.id);
    setMessage("");
    setCode("");
    setError("");
    setMobile(false);
    if (inputRef.current) inputRef.current.focus();
  }

  function deleteChat(chatId, event) {
    event.stopPropagation();
    const remaining = chats.filter((item) => item.id !== chatId);
    setChats(remaining);
    if (active === chatId) setActive(remaining[0]?.id || null);
  }

  async function sendMessage(prefilledMessage) {
    const prompt = (prefilledMessage ?? message).trim();
    if (!prompt || busy) return;

    let targetChat = activeChat;
    if (!targetChat) {
      targetChat = createChat();
      setChats((previous) => [targetChat, ...previous]);
      setActive(targetChat.id);
    }

    const attachedCode = code.trim();
    const userMessage = {
      id: makeId(),
      role: "user",
      content: prompt + (attachedCode ? `\n\n${attachedCode}` : "")
    };
    const assistantId = makeId();

    setChats((previous) => previous.map((item) => {
      if (item.id !== targetChat.id) return item;
      return {
        ...item,
        title: item.messages.length ? item.title : prompt.slice(0, 36),
        messages: [
          ...item.messages,
          userMessage,
          { id: assistantId, role: "assistant", content: "", pending: true }
        ]
      };
    }));

    setMessage("");
    setCode("");
    setShowCode(false);
    setBusy(true);
    setError("");

    try {
      const response = await fetch("/api/chat/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: prompt, code: attachedCode })
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.error || data.detail || `Request failed: HTTP ${response.status}`);
      }
      if (!data.answer) {
        throw new Error("The backend response did not contain an 'answer' field.");
      }

      setChats((previous) => previous.map((item) => {
        if (item.id !== targetChat.id) return item;
        return {
          ...item,
          messages: item.messages.map((entry) =>
            entry.id === assistantId
              ? { ...entry, content: String(data.answer), pending: false }
              : entry
          )
        };
      }));
    } catch (requestError) {
      const reason = requestError.message || "Unknown connection error";
      setError(reason);

      setChats((previous) => previous.map((item) => {
        if (item.id !== targetChat.id) return item;
        return {
          ...item,
          messages: item.messages.map((entry) =>
            entry.id === assistantId
              ? {
                  ...entry,
                  content: `I couldn't get a response from the backend.\n\nError: ${reason}\n\nCheck that Django is running at http://127.0.0.1:8000 and that /api/chat/ is available.`,
                  pending: false
                }
              : entry
          )
        };
      }));
    } finally {
      setBusy(false);
      if (inputRef.current) inputRef.current.focus();
    }
  }

  function handleComposerKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      sendMessage();
    }
  }

  async function copyAnswer(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      setError("Clipboard access failed. You can select and copy the answer manually.");
    }
  }

  async function downloadReport(answer, userContent) {
    try {
      setError("");

      const response = await fetch("/api/reports/pdf/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          title: "StudentCode AI Analysis Report",
          data: {
            status: "success",
            summary: answer,
            code: userContent || "No question or code provided"
          }
        })
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(
          errorData.message ||
          errorData.detail ||
          `PDF generation failed: HTTP ${response.status}`
        );
      }

      const pdfBlob = await response.blob();

      if (pdfBlob.type !== "application/pdf") {
        throw new Error("The server did not return a valid PDF file.");
      }

      const pdfUrl = window.URL.createObjectURL(pdfBlob);
      const link = document.createElement("a");

      link.href = pdfUrl;
      link.download = "StudentCode_AI_Report.pdf";

      document.body.appendChild(link);
      link.click();
      link.remove();

      window.URL.revokeObjectURL(pdfUrl);
    } catch (downloadError) {
      setError(downloadError.message || "Could not download the report.");
    }
  }

  return (
    <div className={`app ${dark ? "dark" : "light"}`}>
      <aside className={`sidebar ${mobile ? "open" : ""}`}>
        <div className="brand">
          <div className="logo"><GraduationCap /></div>
          <b>StudentCode <em>AI</em></b>
          <button className="mobile-x" onClick={() => setMobile(false)} aria-label="Close menu"><X /></button>
        </div>

        <button className="new" onClick={startNewChat}><Plus size={17} /> New chat <span>＋</span></button>

        <label>WORKSPACE</label>
        <div className="nav active"><MessageSquare /> AI Chat</div>
        <div className="nav"><Code2 /> Code Assistant</div>
        <div className="nav"><BookOpen /> Learning &amp; Practical</div>

        <label className="recent">RECENT CHATS <small>{chats.length}</small></label>
        <div className="history">
          {chats.map((item) => (
            <div
              className={`history-item ${active === item.id ? "chosen" : ""}`}
              key={item.id}
              onClick={() => { setActive(item.id); setMobile(false); }}
            >
              <MessageSquare size={15} />
              <span>{item.title}</span>
              <button onClick={(event) => deleteChat(item.id, event)} title="Delete chat" aria-label="Delete chat">
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>

        <div className="side-bottom">
          <div className="status">
            <i className={online ? "up" : "down"} />
            {online ? "Backend connected" : "Backend offline"}
          </div>
          <div className="profile">
            <div className="avatar">SC</div>
            <div><b>Student workspace</b><small>Python · Django</small></div>
            <button className="theme" onClick={() => setDark((value) => !value)} aria-label="Toggle theme">
              {dark ? <Sun /> : <Moon />}
            </button>
          </div>
        </div>
      </aside>

      {mobile && <button className="scrim" onClick={() => setMobile(false)} aria-label="Close menu" />}

      <main>
        <header>
          <div className="crumb">
            <button className="mobile-menu" onClick={() => setMobile(true)} aria-label="Open menu"><Menu /></button>
            Workspace <span>/</span> <b>AI Chat</b>
          </div>
          <div className="model"><i /> Local model <ChevronDown size={14} />
            <button className="theme top-theme" onClick={() => setDark((value) => !value)} aria-label="Toggle theme">
              {dark ? <Sun /> : <Moon />}
            </button>
          </div>
        </header>

        <section className="conversation">
          {activeChat?.messages?.length ? (
            <div className="thread">
              <div className="thread-head">
                <span><Activity size={14} /> CONVERSATION</span>
                <small>{activeChat.messages.filter((item) => item.role === "user").length} messages</small>
              </div>

              {activeChat.messages.map((item, index) => (
                <div className={`message ${item.role}`} key={item.id}>
                  {item.role === "assistant" && <div className="bot"><Bot size={17} /></div>}
                  <div className="bubble">
                    {item.role === "user" ? (
                      <p>{item.content}</p>
                    ) : (
                      <>
                        <Answer text={item.content} />

                        {!item.pending && item.content && (
                          <div style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                            <button
                              className="copy"
                              onClick={() => copyAnswer(item.content)}
                            >
                              <Copy size={13} /> Copy
                            </button>

                            <button
                              className="copy"
                              onClick={() =>
                                downloadReport(
                                  item.content,
                                  activeChat.messages[index - 1]?.content || ""
                                )
                              }
                            >
                              <Download size={13} /> Download PDF Report
                            </button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                  {item.role === "user" && <div className="you">Y</div>}
                </div>
              ))}

              {busy && <div className="thinking"><span /><span /><span /> StudentCode is thinking…</div>}
              <div ref={bottomRef} />
            </div>
          ) : (
            <div className="welcome">
              <div className="spark"><Sparkles /></div>
              <div className="eyebrow">YOUR PYTHON &amp; DJANGO LEARNING PARTNER</div>
              <h1>Learn to code.<br /><span>Understand every line.</span></h1>
              <p>Ask questions, debug errors, and understand your projects — one concept at a time.</p>
              <div className="cards">
                {starters.map(([title, description, prompt], index) => {
                  const icons = [<Code2 key="code" />, <Activity key="debug" />, <BookOpen key="learn" />, <GraduationCap key="practical" />];
                  return (
                    <button className="card" key={title} onClick={() => { setMessage(prompt); if (inputRef.current) inputRef.current.focus(); }}>
                      <span>{icons[index]}</span>
                      <b>{title}</b>
                      <small>{description}</small>
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </section>

        <footer>
          {error && <div className="error">{error}<button onClick={() => setError("")} aria-label="Dismiss error"><X size={14} /></button></div>}
          <div className="composer">
            {showCode && (
              <div className="codebox">
                <div><Code2 size={14} /> Attached code
                  <button onClick={() => { setShowCode(false); setCode(""); }} aria-label="Remove code"><X size={14} /></button>
                </div>
                <textarea value={code} onChange={(event) => setCode(event.target.value)} placeholder="Paste Python or Django code here…" spellCheck="false" />
              </div>
            )}

            <textarea
              ref={inputRef}
              className="prompt"
              rows="1"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              onKeyDown={handleComposerKeyDown}
              placeholder="Ask StudentCode AI anything about Python or Django…"
            />

            <div className="tools">
              <button className={showCode ? "selected" : ""} onClick={() => setShowCode((value) => !value)}>
                <Code2 size={16} /> Add code
              </button>
              <small>Shift + Enter for a new line</small>
              <button className="send" disabled={!message.trim() || busy} onClick={() => sendMessage()}>
                {busy ? "…" : <Send size={16} />} Send
              </button>
            </div>
          </div>
          <p className="disclaimer">AI can make mistakes. Verify important code and test before using it.</p>
        </footer>
      </main>
    </div>
  );
}
