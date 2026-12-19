import { useState, type ChangeEvent, type SyntheticEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { authApi, apiErrorMessage } from "../api/client";
import type { RegisterInput } from "../api/types";
import { useAuth } from "../hooks/useAuth";

type FieldErrors = Partial<Record<keyof RegisterInput | "non_field_errors", string[]>>;

export default function RegisterPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState<RegisterInput>({
    email: "",
    username: "",
    password: "",
    password_confirm: "",
  });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [loading, setLoading] = useState(false);

  const set = (field: keyof RegisterInput) => (e: ChangeEvent<HTMLInputElement>) => { setForm({ ...form, [field]: e.target.value }); };

  const handleSubmit = async (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    setErrors({});
    setLoading(true);
    try {
      await authApi.register(form);
      await login(form.email, form.password);
      void navigate("/");
    } catch (err) {
      const body = axiosBody(err);
      setErrors(body ?? { non_field_errors: [apiErrorMessage(err, "Registration failed.")] });
    } finally {
      setLoading(false);
    }
  };

  const fieldError = (field: keyof RegisterInput) =>
    errors[field]?.[0] ? <span className="field-error">{errors[field][0]}</span> : null;

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h1>TaskManager</h1>
        <p className="subtitle">Create your account</p>
        {errors.non_field_errors?.[0] && <p className="error-msg">{errors.non_field_errors[0]}</p>}
        <form onSubmit={(e) => void handleSubmit(e)}>
          <label htmlFor="reg-email">Email</label>
          <input id="reg-email" type="email" value={form.email} onChange={set("email")} required />
          {fieldError("email")}
          <label htmlFor="reg-username">Username</label>
          <input id="reg-username" type="text" value={form.username} onChange={set("username")} required />
          {fieldError("username")}
          <label htmlFor="reg-password">Password</label>
          <input id="reg-password" type="password" value={form.password} onChange={set("password")} required />
          {fieldError("password")}
          <label htmlFor="reg-confirm">Confirm password</label>
          <input
            id="reg-confirm"
            type="password"
            value={form.password_confirm}
            onChange={set("password_confirm")}
            required
          />
          {fieldError("password_confirm")}
          <button type="submit" disabled={loading}>
            {loading ? "Creating account…" : "Create account"}
          </button>
        </form>
        <p className="switch-link">
          Already registered? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </div>
  );
}

function axiosBody(err: unknown): FieldErrors | null {
  if (typeof err === "object" && err !== null && "response" in err) {
    const response = (err as { response?: { data?: unknown } }).response;
    if (response?.data && typeof response.data === "object") return response.data;
  }
  return null;
}
