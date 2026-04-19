import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { authApi } from "../api/client";
import { useAuth } from "../hooks/useAuth";

export default function RegisterPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    email: "",
    username: "",
    password: "",
    password_confirm: "",
  });
  const [errors, setErrors] = useState({});
  const [loading, setLoading] = useState(false);

  const set = (field) => (e) => setForm({ ...form, [field]: e.target.value });

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrors({});
    setLoading(true);
    try {
      await authApi.register(form);
      await login(form.email, form.password);
      navigate("/");
    } catch (err) {
      setErrors(err.response?.data || { non_field_errors: ["Registration failed."] });
    } finally {
      setLoading(false);
    }
  };

  const fieldError = (field) =>
    errors[field] ? <span className="field-error">{errors[field][0]}</span> : null;

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h1>TaskManager</h1>
        <p className="subtitle">Create your account</p>
        {errors.non_field_errors && (
          <p className="error-msg">{errors.non_field_errors[0]}</p>
        )}
        <form onSubmit={handleSubmit}>
          <label>Email</label>
          <input type="email" value={form.email} onChange={set("email")} required />
          {fieldError("email")}

          <label>Username</label>
          <input type="text" value={form.username} onChange={set("username")} required />
          {fieldError("username")}

          <label>Password</label>
          <input type="password" value={form.password} onChange={set("password")} required />
          {fieldError("password")}

          <label>Confirm Password</label>
          <input
            type="password"
            value={form.password_confirm}
            onChange={set("password_confirm")}
            required
          />
          {fieldError("password_confirm")}

          <button type="submit" disabled={loading}>
            {loading ? "Creating account…" : "Register"}
          </button>
        </form>
        <p className="switch-link">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </div>
  );
}
