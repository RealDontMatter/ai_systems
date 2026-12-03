import { useState } from 'react'
import './App.css'

const models = [
  { label: 'Qwen3 1.7B', value: 'qwen3:1.7b' },
  { label: 'Qwen3 4B Instruct', value: 'qwen3:4b-instruct-2507-q4_K_M' },
  { label: 'Qwen3 8B', value: 'qwen3:8b' },
]

async function readOllamaStream(response, onContent) {
  if (!response.body) throw new Error('Ollama не повернула потік відповіді.')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let recipe = ''

  const consumeLine = (line) => {
    if (!line.trim()) return

    let event
    try {
      event = JSON.parse(line)
    } catch {
      throw new Error('Ollama повернула некоректний фрагмент відповіді.')
    }
    if (event.error) throw new Error(event.error)

    const content = event.message?.content
    if (typeof content !== 'string' || !content) return

    recipe += content
    onContent(recipe)
  }

  while (true) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    lines.forEach(consumeLine)

    if (done) {
      consumeLine(buffer)
      break
    }
  }

  if (!recipe.trim()) throw new Error('Ollama повернула порожню відповідь. Спробуй ще раз.')
}

function App() {
  const [ingredients, setIngredients] = useState('')
  const [dietaryPreference, setDietaryPreference] = useState('Без особливих побажань')
  const [selectedModel, setSelectedModel] = useState('qwen3:8b')
  const [messages, setMessages] = useState([])
  const [isThinking, setIsThinking] = useState(false)
  const [error, setError] = useState('')

  const quickIngredients = ['Яйця', 'Помідори', 'Курка', 'Сир']

  const addIngredient = (ingredient) => {
    setIngredients((current) => {
      const next = current.trim()
      return next ? `${next}, ${ingredient.toLowerCase()}` : ingredient
    })
  }

  const generateRecipe = async (event) => {
    event.preventDefault()
    const trimmedIngredients = ingredients.trim()

    if (!trimmedIngredients || isThinking) return

    setMessages((current) => [
      ...current,
      { type: 'user', text: trimmedIngredients, preference: dietaryPreference },
    ])
    setIngredients('')
    setError('')
    setIsThinking(true)

    const responseId = crypto.randomUUID()
    let responseStarted = false
    let recipe = ''

    try {
      const requestModel = selectedModel
      const response = await fetch('/ollama/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: AbortSignal.timeout(120_000),
        body: JSON.stringify({
          model: requestModel,
          stream: true,
          think: false,
          messages: [
            {
              role: 'system',
              content: 'Ти професійний кухар. Склади практичний, безпечний і простий рецепт українською лише з доступних їстівних продуктів. Обов’язково врахуй дієтичне побажання. Якщо серед названих предметів є неїстівні, токсичні або нехарчові речі (наприклад, цвяхи, батарейки, пластик чи папір), не пропонуй рецепт, не радь їх нагрівати або куштувати; коротко поясни, що це не їжа, попроси перелічити їстівні продукти й застережи не вживати ці предмети. Не вигадуй інгредієнтів, яких немає в переліку.',
            },
            {
              role: 'user',
              content: `Продукти: ${trimmedIngredients}\nПобажання до харчування: ${dietaryPreference}`,
            },
          ],
          options: { temperature: 0.7, num_ctx: 8192, num_predict: 800 },
        }),
      })

      if (!response.ok) {
        let data
        try {
          data = await response.json()
        } catch {
          throw new Error('Не вдалося з’єднатися з Ollama. Переконайся, що сервіс запущений.')
        }
        const detail = data.error || 'Ollama не змогла обробити запит.'
        if (response.status === 404 || /model .* not found/i.test(detail)) {
          throw new Error(`Модель ${requestModel} не знайдена. Завантаж її командою: ollama pull ${requestModel}`)
        }
        throw new Error(detail)
      }

      responseStarted = true
      setMessages((current) => [...current, {
        id: responseId,
        type: 'bot',
        text: '',
        model: requestModel,
        isStreaming: true,
      }])

      await readOllamaStream(response, (content) => {
        recipe = content
        setMessages((current) => current.map((message) => message.id === responseId
          ? { ...message, text: content }
          : message))
      })
      setMessages((current) => current.map((message) => message.id === responseId
        ? { ...message, isStreaming: false }
        : message))
    } catch (requestError) {
      if (responseStarted) {
        setMessages((current) => recipe
          ? current.map((message) => message.id === responseId ? { ...message, isStreaming: false } : message)
          : current.filter((message) => message.id !== responseId))
      }
      const message = requestError.name === 'TimeoutError'
        ? 'Ollama не відповіла за 2 хвилини. Перевір модель і спробуй ще раз.'
        : requestError instanceof TypeError
          ? 'Не вдалося з’єднатися з Ollama. Переконайся, що сервіс запущений.'
          : requestError.message
      setError(message)
    } finally {
      setIsThinking(false)
    }
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="Шеф-кухар, на головну">
          <span className="brand-mark" aria-hidden="true">✦</span>
          <span>Шеф-кухар</span>
        </a>
        <div className="status"><span className="status-dot" />Локальна Ollama</div>
      </header>

      <section className="intro">
        <p className="eyebrow">Розумна кухня для реального життя</p>
        <h1>Що приготуємо<br /><em>з того, що є?</em></h1>
        <p className="intro-copy">Розкажи мені про залишки в холодильнику — я складу смачний рецепт без зайвих покупок.</p>
      </section>

      <section className="chat-panel" aria-label="Чат із Шеф-кухарем">
        <div className="chat-heading">
          <div>
            <span className="section-label">Твій кулінарний помічник</span>
            <h2>Почнемо з холодильника</h2>
          </div>
          <span className="chef-avatar" aria-hidden="true">👨‍🍳</span>
        </div>

        <div className="conversation" aria-live="polite">
          {messages.length === 0 && (
            <div className="welcome-message">
              <span className="message-avatar">👨‍🍳</span>
              <div className="message-bubble">
                <strong>Привіт! Я твій Шеф-кухар.</strong>
                <p>Напиши, що знайшлося в холодильнику, а я перетворю це на вечерю.</p>
              </div>
            </div>
          )}

          {messages.map((message, index) => message.type === 'user' ? (
            <div className="user-message" key={`${message.text}-${index}`}>
              <div className="user-bubble"><strong>У мене є:</strong><br />{message.text}<small>{message.preference}</small></div>
            </div>
          ) : (
            <article className="recipe-card" key={message.id ?? `${message.text}-${index}`}>
              <div className="recipe-topline"><span>Рецепт від Шефа</span><span>{message.model}</span></div>
              <p className={`recipe-answer${message.isStreaming ? ' is-streaming' : ''}`}>{message.text}</p>
            </article>
          ))}

          {isThinking && !messages.some((message) => message.isStreaming && message.text) && <div className="thinking"><span className="message-avatar">👨‍🍳</span><div className="typing"><i /><i /><i /></div></div>}
        </div>

        <form className="recipe-form" onSubmit={generateRecipe}>
          <div className="model-row">
            <label htmlFor="model">Модель локально</label>
            <select id="model" value={selectedModel} onChange={(event) => setSelectedModel(event.target.value)}>
              {models.map((model) => <option value={model.value} key={model.value}>{model.label}</option>)}
            </select>
          </div>
          <label htmlFor="ingredients">Залишки в холодильнику</label>
          <textarea
            id="ingredients"
            value={ingredients}
            onChange={(event) => setIngredients(event.target.value)}
            placeholder="Наприклад: рис, морква, куряче філе..."
            rows="2"
          />
          <div className="form-footer">
            <div className="quick-add" aria-label="Швидко додати продукт">
              {quickIngredients.map((ingredient) => <button type="button" key={ingredient} onClick={() => addIngredient(ingredient)}>+ {ingredient}</button>)}
            </div>
            <button className="send-button" type="submit" disabled={!ingredients.trim() || isThinking}>
              <span>Створити рецепт</span><span aria-hidden="true">↗</span>
            </button>
          </div>
          <div className="preference-row">
            <label htmlFor="preference">Побажання до харчування</label>
            <select id="preference" value={dietaryPreference} onChange={(event) => setDietaryPreference(event.target.value)}>
              <option>Без особливих побажань</option>
              <option>Вегетаріанське</option>
              <option>Без глютену</option>
              <option>Швидкий перекус (до 15 хв)</option>
            </select>
          </div>
          {error && <p className="error-message" role="alert">{error}</p>}
        </form>
      </section>

      <footer><span>Готуй сміливо</span><span>•</span><span>Їж із задоволенням</span></footer>
    </main>
  )
}

export default App
