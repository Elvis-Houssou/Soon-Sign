import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api";
import { StepSource } from "./StepSource";

const api = vi.fn();
vi.mock("@/lib/api", async (orig) => ({ ...(await orig<typeof import("@/lib/api")>()), api: (...a: unknown[]) => api(...a) }));
const prepareImage = vi.fn(async (f: File, o: { bw: boolean }) => new Blob([`small-${o.bw}`], { type: "image/jpeg" }));
vi.mock("@/lib/scan", () => ({ prepareImage: (f: File, o: { bw: boolean }) => prepareImage(f, o) }));

beforeEach(() => {
  api.mockReset();
  prepareImage.mockClear();
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
});

const jpg = (n: string) => new File(["big"], n, { type: "image/jpeg" });

describe("étape document", () => {
  it("appareil photo du téléphone et import", () => {
    render(<StepSource onCreated={vi.fn()} />);
    const cam = screen.getByLabelText("Prendre en photo");
    expect(cam).toHaveAttribute("accept", "image/*");
    expect(cam).toHaveAttribute("capture", "environment");
    expect(cam).toHaveAttribute("multiple");
    expect(screen.getByLabelText("Importer un fichier")).toHaveAttribute("accept", ".pdf,.docx,image/jpeg,image/png");
  });

  it("titre repris du nom du fichier, et obligatoire", async () => {
    render(<StepSource onCreated={vi.fn()} />);
    await userEvent.upload(screen.getByLabelText("Importer un fichier"), new File(["%PDF"], "Contrat_bail-2027.pdf", { type: "application/pdf" }));
    expect(screen.getByLabelText("Titre du document")).toHaveValue("Contrat bail 2027");
    await userEvent.clear(screen.getByLabelText("Titre du document"));
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Donnez un titre au document.");
    expect(api).not.toHaveBeenCalled();
  });

  it("photos réduites (noir et blanc) puis envoyées en multipart", async () => {
    let done!: (v: unknown) => void;
    api.mockReturnValue(new Promise((r) => (done = r)));
    const onCreated = vi.fn();
    render(<StepSource onCreated={onCreated} />);
    await userEvent.type(screen.getByLabelText("Titre du document"), "Contrat 2027");
    await userEvent.upload(screen.getByLabelText("Prendre en photo"), [jpg("p1.jpg"), jpg("p2.jpg")]);
    await userEvent.click(screen.getByLabelText("Noir et blanc"));
    expect(screen.getByText("2 pages")).toBeInTheDocument();
    const btn = screen.getByRole("button", { name: "Continuer" });
    await userEvent.click(btn);
    expect(btn).toBeDisabled();
    await userEvent.click(btn);
    expect(api).toHaveBeenCalledTimes(1);
    expect(prepareImage).toHaveBeenCalledTimes(2);
    expect(prepareImage.mock.calls[0][1]).toEqual({ bw: true });
    const [path, init] = api.mock.calls[0];
    expect(path).toBe("/api/documents");
    expect(init.method).toBe("POST");
    const fd = init.body as FormData;
    expect(fd.get("title")).toBe("Contrat 2027");
    expect(fd.getAll("files")).toHaveLength(2);
    expect(await (fd.getAll("files")[0] as File).text()).toBe("small-true");
    expect(fd.has("folder_id")).toBe(false);
    done({ id: "d1", ref: "SS-1", title: "Contrat 2027", status: "draft", page_count: 2 });
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith({ id: "d1", ref: "SS-1", title: "Contrat 2027", status: "draft", page_count: 2 }));
  });

  it("un PDF importé part tel quel ; erreur du backend affichée", async () => {
    api.mockRejectedValue(new ApiError(415, "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG."));
    render(<StepSource onCreated={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Titre du document"), "Bail");
    const pdf = new File(["%PDF-1.7"], "bail.pdf", { type: "application/pdf" });
    await userEvent.upload(screen.getByLabelText("Importer un fichier"), pdf);
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Format non pris en charge. Utilisez PDF, Word, JPG ou PNG.");
    expect(prepareImage).not.toHaveBeenCalled();
    expect(await ((api.mock.calls[0][1].body as FormData).get("files") as File).text()).toBe("%PDF-1.7");
    expect(screen.getByRole("button", { name: "Continuer" })).toBeEnabled();
  });

  it("photo illisible : message clair, rien n'est envoyé", async () => {
    prepareImage.mockRejectedValueOnce(new DOMException("decode", "InvalidStateError"));
    render(<StepSource onCreated={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Titre du document"), "Reçu");
    await userEvent.upload(screen.getByLabelText("Prendre en photo"), [jpg("p1.jpg")]);
    await userEvent.click(screen.getByRole("button", { name: "Continuer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("La photo 1 n'a pas pu être lue (format non pris en charge). Prenez-la à nouveau ou importez un JPG ou un PNG.");
    expect(api).not.toHaveBeenCalled();
  });

  it("une page capturée peut être retirée", async () => {
    render(<StepSource onCreated={vi.fn()} />);
    await userEvent.upload(screen.getByLabelText("Prendre en photo"), [jpg("p1.jpg"), jpg("p2.jpg")]);
    await userEvent.click(screen.getAllByRole("button", { name: /Retirer la page/ })[0]);
    expect(screen.getByText("1 page")).toBeInTheDocument();
  });
});
