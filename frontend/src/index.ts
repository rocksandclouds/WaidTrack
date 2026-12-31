import "@fontsource-variable/josefin-sans";
import "@fontsource-variable/noto-sans";
import "material-icons/iconfont/filled.css";
import "./app.scss";
import "./core/theme.svelte";
import { mount } from "svelte";
import App from "./App.svelte";

export default mount(App, { target: document.getElementById("app")! });
