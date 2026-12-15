import { useMemo, useState } from "react";

export interface BuzonBasico { username: string; name?: string | null; active?: boolean }

/** Sin tildes, en minúsculas y con s/z y b/v equivalentes: «peres» encuentra «Pérez». */
export function normalizar(t: string): string {
  return (t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/z/g, "s").replace(/v/g, "b");
}

/** Todas las palabras escritas deben aparecer en el nombre o en la dirección, en cualquier orden. */
export function coincide(buzon: BuzonBasico, texto: string): boolean {
  const base = normalizar((buzon.name || "") + " " + buzon.username);
  return normalizar(texto).split(/\s+/).filter(Boolean).every((p) => base.includes(p));
}

/**
 * Campo de destino que busca el buzón por nombre de la persona o por dirección (14/12/2026).
 * Se puede seguir escribiendo una dirección completa a mano (por ejemplo, un destino externo).
 */
export function BuscadorBuzon({ valor, onCambio, buzones }: { valor: string; onCambio: (v: string) => void; buzones: BuzonBasico[] }) {
  const [abierto, setAbierto] = useState(false);
  const sugeridos = useMemo(() => {
    const t = valor.trim();
    if (t.length < 2 || buzones.some((b) => b.username === t.toLowerCase())) return [];
    return buzones.filter((b) => coincide(b, t)).slice(0, 8);
  }, [valor, buzones]);

  return (
    <div className="relative">
      <input
        placeholder="Destino: escribe el nombre de la persona o su correo"
        value={valor}
        onChange={(e) => { onCambio(e.target.value); setAbierto(true); }}
        onFocus={() => setAbierto(true)}
        onBlur={() => setTimeout(() => setAbierto(false), 150)}
        title="Buzón que recibirá los correos del alias. Puedes buscarlo por el nombre de la persona."
        className="w-full px-3 py-2 border border-ms-gray-40 rounded text-sm"
      />
      {abierto && sugeridos.length > 0 && (
        <ul className="absolute z-10 left-0 right-0 mt-1 bg-white border border-ms-gray-30 rounded shadow-lg max-h-64 overflow-auto">
          {sugeridos.map((b) => (
            <li key={b.username}>
              <button
                type="button"
                onMouseDown={(e) => { e.preventDefault(); onCambio(b.username); setAbierto(false); }}
                className="w-full text-left px-3 py-2 hover:bg-ms-blue-lighter/50"
              >
                <span className="block text-sm text-ms-gray-130">{b.name || b.username}</span>
                <span className="block text-xs text-ms-gray-60">{b.username}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {abierto && valor.trim().length >= 2 && !valor.includes("@") && sugeridos.length === 0 && (
        <div className="absolute z-10 left-0 right-0 mt-1 bg-white border border-ms-gray-30 rounded shadow-lg px-3 py-2 text-xs text-ms-gray-60">
          Ningún buzón coincide con «{valor.trim()}».
        </div>
      )}
    </div>
  );
}
