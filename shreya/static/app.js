let token=localStorage.getItem("sw_token")||"",user=JSON.parse(localStorage.getItem("sw_user")||"null"),mode="login",records=[];const $=x=>document.querySelector(x);
async function api(p,o={}){o.headers={...(o.headers||{}),...(token?{Authorization:"Bearer "+token}:{})};if(o.body)o.headers["Content-Type"]="application/json";
let r=await fetch(p,o),d=await r.json();if(!r.ok)throw Error(d.message||"Request failed");return d}
function authMode(m){mode=m;$("#loginTab").classList.toggle("sel",m==="login");$("#regTab").classList.toggle("sel",m==="register");$("#nameWrap").classList.toggle("hide",m==="login");$("#authSubmit").textContent=m==="login"?"Login":"Create account";$("#authMsg").textContent=""}
$("#loginTab").onclick=()=>authMode("login");$("#regTab").onclick=()=>authMode("register");
$("#authForm").onsubmit=async e=>{e.preventDefault();let body={name:$("#name").value,email:$("#email").value,password:$("#password").value};try{if(mode==="register"){await api("/api/register",{method:"POST",body:JSON.stringify(body)});authMode("login");$("#authMsg").textContent="Account created. Please log in.";return}let d=await api("/api/login",{method:"POST",body:JSON.stringify(body)});token=d.token;user=d.user;localStorage.setItem("sw_token",token);localStorage.setItem("sw_user",JSON.stringify(user));show()}catch(x){$("#authMsg").textContent=x.message}};
function show(){let ok=!!token&&!!user;document.querySelectorAll("nav button[data-page=users]").forEach(b=>b.classList.toggle("hide",!!user&&user.role!=="admin"));$("#auth").classList.toggle("hide",ok);$("#app").classList.toggle("hide",!ok);if(ok){$("#userLabel").textContent=user.name;page("dashboard")}}
$("#logout").onclick=async()=>{try{await api("/api/logout",{method:"POST"})}catch{}token="";user=null;localStorage.clear();show()};
document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>page(b.dataset.page));
const n=x=>Number(x||0).toLocaleString(undefined,{maximumFractionDigits:2});
async function page(p){document.querySelectorAll("nav button").forEach(b=>b.classList.toggle("active",b.dataset.page===p));try{
if(p==="dashboard"){
  let d=await api("/api/dashboard"),s=d.summary;
  await get();
  const scope=user.role==="admin"?"All registered users":"Your account";
  render("Dashboard",`
    <div class="cards">
      ${metricWithDate("Total waste", n(s.total_waste_kg) + " kg")}
      ${metricWithDate("Waste recycled", n(s.total_recycled_kg) + " kg")}
      ${metricWithDate("Carbon emissions", n(s.total_carbon_kg) + " kg CO₂e")}
      ${metric("Total records", n(s.total_records))}
    </div>
    <div class="card trend-toolbar"><div><h3>Waste and Carbon Analytics</h3><p class="muted">${scope} · Select a time range to update both trend charts.</p></div><div><label for="trendPeriod">View trend by</label><select id="trendPeriod"><option value="daily">Day wise</option><option value="weekly">Week wise</option><option value="monthly" selected>Month wise</option><option value="yearly">Year wise</option></select></div></div>
    <div class="chart-grid">
      <section class="card chart-card"><div class="chart-heading"><b>Waste Generation Trend</b><span class="muted">Quantity (kg)</span></div><div id="wasteTrend"></div></section>
      <section class="card chart-card"><div class="chart-heading"><b>Carbon Emission Trend</b><span class="muted">Estimated CO₂e (kg)</span></div><div id="carbonTrend"></div></section>
      <section class="card chart-card"><div class="chart-heading"><b>Waste by Category</b><span class="muted">Total quantity (kg)</span></div>${categoryDonut(records)}</section>
      <section class="card chart-card"><div class="chart-heading"><b>Recycling Progress</b><span class="muted">Recycled vs not recycled</span></div>${recyclingDonut(records)}</section>
    </div>
    ${user.role==="admin"?`<h3 class="section">User-wise waste summary</h3>${staffSummary(d.staff||[])}`:""}
    <p class="muted chart-note">Staff users see only their own records. Admin sees combined records from all users. Carbon = quantity × dataset-derived emission factor.</p>
  `);
  const periodSelect=$("#trendPeriod");
  const refresh=()=>loadTrendCharts(periodSelect.value);
  periodSelect.onchange=refresh; await refresh();
}
else if(p==="waste"){await get();render("Waste Data Entry",form()+`<h3 class="section">Waste records</h3>${table()}`);$("#wform").onsubmit=save;bindDel()}
else if(p==="recycling"){await get();let q=records.reduce((a,r)=>a+ +r.quantity_kg,0),v=records.reduce((a,r)=>a+ +r.recycled_kg,0);render("Recycling",`<div class="cards">${metric("Recycled",n(v)+" kg")}${metric("Recycling rate",(q?n(v/q*100):0)+"%")}${metric("Not recycled",n(q-v)+" kg")}${metric("Records",records.length)}</div><h3 class="section">Waste records</h3>${table()}`)}
else if(p==="carbon"){await get();let c=records.reduce((a,r)=>a+r.quantity_kg*r.emission_factor,0);render("Carbon Emissions",`<div class="card"><div class="label">Estimated carbon emissions</div><div class="value">${n(c)} kg CO₂e</div><p class="muted">Calculated as quantity × emission factor.</p></div>${table()}`)}

else if (p === "alerts") {

    await get();

    const totalWaste = records.reduce(
        (sum, r) => sum + (Number(r.quantity_kg) || 0), 0
    );

    const totalRecycled = records.reduce(
        (sum, r) => sum + (Number(r.recycled_kg) || 0), 0
    );

    const unrecycled = Math.max(0, totalWaste - totalRecycled);

    const alerts = [];

    // Alert 1: No waste records
    if (records.length === 0) {
        alerts.push({
            type: "INFO",
            title: "No Waste Records",
            message: "Please add waste records to monitor campus sustainability."
        });
    }

    // Alert 2: Low recycling rate
    if (totalWaste > 0 && (unrecycled / totalWaste) >= 0.5) {
        alerts.push({
            type: "WARNING",
            title: "Low Recycling Rate",
            message: "More than 50% of recorded waste has not been recycled. Improve recycling activities."
        });
    }

    // Alert 3: High waste quantity
    const highWaste = records.filter(
        r => Number(r.quantity_kg) >= 20
    );

    if (highWaste.length > 0) {
        alerts.push({
            type: "WARNING",
            title: "High Waste Generation",
            message: `${highWaste.length} waste record(s) contain 20 kg or more. Review waste generation at these locations.`
        });
    }

    // Alert 4: Incorrect recycled quantity
    const invalidRecords = records.filter(
        r => Number(r.recycled_kg) > Number(r.quantity_kg)
    );

    if (invalidRecords.length > 0) {
        alerts.push({
            type: "ERROR",
            title: "Invalid Recycling Data",
            message: "Some records show recycled waste greater than total waste. Please check the entries."
        });
    }

    render("Smart Alerts", `
        <div class="card">
            <h3>Campus Sustainability Alerts</h3>

            <p class="muted">
                Alerts are generated using your saved waste records.
            </p>

            <h2 class="green">${alerts.length} Alerts</h2>
        </div>

        <div class="card">

            ${
                alerts.length > 0
                ? alerts.map(a => `
                    <div class="recommend">
                        <b>
                            ${escapeHTML(a.type)} -
                            ${escapeHTML(a.title)}
                        </b>

                        <p class="muted">
                            ${escapeHTML(a.message)}
                        </p>
                    </div>
                `).join("")
                : `
                    <div class="notice">
                        Great! No alerts at the moment.
                    </div>
                `
            }

        </div>
    `);
}




else if(p==="predictions"){render("Predictions & Anomalies",`<div class="card"><h3>Waste and carbon analysis</h3><p class="muted">Run analysis on your recorded waste entries.</p><button class="primary" id="run">Run analysis</button><div id="result"></div></div>`);$("#run").onclick=analysis}
else if(p==="reports"){
  await get();
  const d=await api("/api/dashboard"),s=d.summary;
  render("Analytics & Reports",`
    <div class="cards">
      ${metric("Total waste generated",n(s.total_waste_kg)+" kg")}
      ${metric("Estimated carbon",n(s.total_carbon_kg)+" kg CO₂e")}
      ${metric("Waste recycled",n(s.total_recycled_kg)+" kg")}
      ${metric("Recycling rate",(s.total_waste_kg?(s.total_recycled_kg/s.total_waste_kg*100):0).toFixed(1)+"%")}
    </div>
    <div class="card trend-toolbar"><div><h3>Waste and carbon trends</h3><p class="muted">Choose day, week, month or year grouping.</p></div><div><label for="reportPeriod">View trend by</label><select id="reportPeriod"><option value="daily">Day wise</option><option value="weekly">Week wise</option><option value="monthly" selected>Month wise</option><option value="yearly">Year wise</option></select></div></div>
    <div class="chart-grid"><section class="card chart-card"><b>Waste Generation Trend</b><div id="reportWasteTrend"></div></section><section class="card chart-card"><b>Carbon Emission Trend</b><div id="reportCarbonTrend"></div></section><section class="card chart-card"><b>Waste by Category</b>${categoryDonut(records)}</section></div>
    <div class="card"><h3>Export report</h3><p class="muted">Download saved records as a CSV file.</p><button class="primary" id="csv">Download CSV</button></div>
    <h3 class="section">Waste record details</h3>${table()}
  `);
  $("#csv").onclick=csv; $("#reportPeriod").onchange=()=>loadTrendCharts($("#reportPeriod").value,"report");
  await loadTrendCharts("monthly","report"); bindDel();
}
else if(p==="recommendations"){render("Recommendations",`<div class="card">${["Improve source segregation by using separate bins for wet, dry, recyclable and hazardous waste.","Increase recycling participation and track recycled quantities by department.","Reduce single-use plastics and avoidable food waste.","Enter waste data regularly for more useful trend analysis."].map((x,i)=>`<div class="recommend"><b>${["♻ Segregate waste","🌱 Improve recycling","↓ Reduce waste","▤ Track consistently"][i]}</b><p class="muted">${x}</p></div>`).join("")}</div>`)}
else if(p==="users"){await userManagement()}
else if(p==="settings"){render("Settings",`<div class="card"><h3>Account details</h3><p>Name: ${user.name}</p><p>Email: ${user.email}</p><p>Role: ${user.role}</p></div>`)}
}catch(e){render("Error",`<div class="notice">${e.message}</div>`)}}
async function userManagement(){
    const users = await api("/api/users");

    render("User Management", `
        <div class="card">
            <h3>Add New User</h3>
            <form id="addUserForm">
                <div class="formgrid">
                    <div>
                        <label>Full name</label>
                        <input id="newUserName" required placeholder="Enter full name">
                    </div>
                    <div>
                        <label>Email address</label>
                        <input id="newUserEmail" type="email" required placeholder="Enter email">
                    </div>
                    <div>
                        <label>Password</label>
                        <input id="newUserPassword" type="password" minlength="8" required placeholder="At least 8 characters">
                    </div>
                    <div>
                        <label>Role</label>
                        <select id="newUserRole">
                            <option value="staff">Staff</option>
                            <option value="admin">Admin</option>
                        </select>
                    </div>
                </div>
                <button class="primary" type="submit">Create User</button>
                <span id="userFormMessage" class="muted"></span>
            </form>
        </div>

        <div class="card">
            <h3>Registered Users (${users.length})</h3>
            <div class="tablebox">
                <table>
                    <tr>
                        <th>ID</th>
                        <th>Name</th>
                        <th>Email</th>
                        <th>Role</th>
                        <th>Status</th>
                        <th>Actions</th>
                    </tr>
                    ${users.map(item => `
                        <tr>
                            <td>${item.id}</td>
                            <td>${escapeHTML(item.name)}</td>
                            <td>${escapeHTML(item.email)}</td>
                            <td>
                                <select class="roleSelect" data-id="${item.id}" ${item.id === user.id ? "disabled" : ""}>
                                    <option value="staff" ${item.role === "staff" ? "selected" : ""}>Staff</option>
                                    <option value="admin" ${item.role === "admin" ? "selected" : ""}>Admin</option>
                                </select>
                            </td>
                            <td>${item.is_active ? "Active" : "Deactivated"}</td>
                            <td>
                                ${item.id === user.id
                                    ? "<span class='muted'>Current account</span>"
                                    : `
                                        <button class="primary statusBtn" data-id="${item.id}" data-active="${item.is_active}">
                                            ${item.is_active ? "Deactivate" : "Activate"}
                                        </button>
                                        <button class="danger deleteUserBtn" data-id="${item.id}">Delete</button>
                                    `
                                }
                            </td>
                        </tr>
                    `).join("")}
                </table>
            </div>
        </div>
    `);

    $("#addUserForm").onsubmit = async event => {
        event.preventDefault();
        const message = $("#userFormMessage");
        try {
            await api("/api/users", {
                method: "POST",
                body: JSON.stringify({
                    name: $("#newUserName").value,
                    email: $("#newUserEmail").value,
                    password: $("#newUserPassword").value,
                    role: $("#newUserRole").value
                })
            });
            await userManagement();
        } catch (error) {
            message.textContent = error.message;
        }
    };

    document.querySelectorAll(".roleSelect").forEach(select => {
        select.onchange = async () => {
            try {
                await api("/api/users/" + select.dataset.id, {
                    method: "PATCH",
                    body: JSON.stringify({role: select.value})
                });
                await userManagement();
            } catch (error) {
                alert(error.message);
                await userManagement();
            }
        };
    });

    document.querySelectorAll(".statusBtn").forEach(button => {
        button.onclick = async () => {
            const id = button.dataset.id;
            const active = button.dataset.active === "1";
            const action = active ? "deactivate" : "activate";

            if (!confirm("Are you sure you want to " + action + " this account?")) return;

            try {
                await api("/api/users/" + id, {
                    method: "PATCH",
                    body: JSON.stringify({is_active: !active})
                });
                await userManagement();
            } catch (error) {
                alert(error.message);
            }
        };
    });

    document.querySelectorAll(".deleteUserBtn").forEach(button => {
        button.onclick = async () => {
            if (!confirm("Delete this user account and all waste records belonging to this user?")) return;

            try {
                await api("/api/users/" + button.dataset.id, {method: "DELETE"});
                await userManagement();
            } catch (error) {
                alert(error.message);
            }
        };
    });
}

function escapeHTML(value){
    return String(value).replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    }[character]));
}


async function userManagement(message = "") {
    try {
        const users = await api("/api/users");

        render("User Management", `
            <div class="card">
                <h3>Add New User / Staff</h3>

                <form id="userForm">
                    <div class="formgrid">
                        <div>
                            <label>Full Name</label>
                            <input id="newName" required placeholder="Enter name">
                        </div>

                        <div>
                            <label>Email</label>
                            <input id="newEmail" type="email" required
                                   placeholder="Enter email">
                        </div>

                        <div>
                            <label>Password</label>
                            <input id="newPassword" type="password"
                                   minlength="8" required
                                   placeholder="Minimum 8 characters">
                        </div>

                        <div>
                            <label>User Role</label>
                            <select id="newRole">
                                <option value="staff">Staff</option>
                                <option value="admin">Admin</option>
                            </select>
                        </div>
                    </div>

                    <button class="primary" type="submit">
                        Add User
                    </button>

                    <p id="userMsg" class="muted">${message}</p>
                </form>
            </div>

            <h3 class="section">Registered Users</h3>

            <div class="tablebox">
                <table>
                    <tr>
                        <th>ID</th>
                        <th>Name</th>
                        <th>Email</th>
                        <th>Role</th>
                        <th>Status</th>
                        <th>Action</th>
                    </tr>

                    ${users.map(u => `
                        <tr>
                            <td>${u.id}</td>
                            <td>${u.name}</td>
                            <td>${u.email}</td>
                            <td>${u.role}</td>
                            <td>
                                ${u.is_active ? "Active" : "Inactive"}
                            </td>
                            <td>
                                <button class="primary toggleUser"
                                    data-id="${u.id}"
                                    data-active="${u.is_active}">
                                    ${u.is_active ? "Deactivate" : "Activate"}
                                </button>

                                <button class="danger deleteUser"
                                    data-id="${u.id}">
                                    Delete
                                </button>
                            </td>
                        </tr>
                    `).join("")}
                </table>
            </div>
        `);

        // Add a new user or staff
        document.querySelector("#userForm").onsubmit =
            async function(e) {
                e.preventDefault();

                try {
                    await api("/api/users", {
                        method: "POST",
                        body: JSON.stringify({
                            name: document.querySelector("#newName").value,
                            email: document.querySelector("#newEmail").value,
                            password: document.querySelector("#newPassword").value,
                            role: document.querySelector("#newRole").value
                        })
                    });

                    await userManagement("User created successfully!");
                } catch (error) {
                    document.querySelector("#userMsg").textContent =
                        error.message;
                }
            };

        // Activate or deactivate a user
        document.querySelectorAll(".toggleUser").forEach(button => {
            button.onclick = async function() {
                const id = this.dataset.id;
                const active = this.dataset.active === "1";

                try {
                    await api("/api/users/" + id, {
                        method: "PATCH",
                        body: JSON.stringify({
                            is_active: !active
                        })
                    });

                    await userManagement("User status updated!");
                } catch (error) {
                    alert(error.message);
                }
            };
        });

        // Delete a user
        document.querySelectorAll(".deleteUser").forEach(button => {
            button.onclick = async function() {
                const id = this.dataset.id;

                if (!confirm(
                    "Are you sure you want to delete this user and their waste records?"
                )) {
                    return;
                }

                try {
                    await api("/api/users/" + id, {
                        method: "DELETE"
                    });

                    await userManagement("User deleted successfully!");
                } catch (error) {
                    alert(error.message);
                }
            };
        });

    } catch (error) {
        render("User Management",
            `<div class="notice">${error.message}
            This page is available only to administrators.</div>`
        );
    }
}


async function loadTrendCharts(period, target="dashboard"){
  try{
    const data=await api("/api/trends?period="+encodeURIComponent(period));
    const waste=trendBarChart(data.trends,"waste_kg","waste-fill");
    const carbon=trendBarChart(data.trends,"carbon_kg","carbon-fill");
    const wId=target==="report"?"#reportWasteTrend":"#wasteTrend";
    const cId=target==="report"?"#reportCarbonTrend":"#carbonTrend";
    if($(wId)) $(wId).innerHTML=waste;
    if($(cId)) $(cId).innerHTML=carbon;
  }catch(error){const id=target==="report"?"#reportWasteTrend":"#wasteTrend";if($(id))$(id).textContent=error.message;}
}
function trendBarChart(rows,key,fill){
  if(!rows||!rows.length)return chartEmpty();
  const items=rows.slice(-12),max=Math.max(...items.map(r=>Number(r[key])||0),1);
  return `<div class="bar-chart">${items.map(r=>{const v=Number(r[key])||0;return `<div class="bar-column"><span class="bar-value">${n(v)}</span><div class="bar-track"><div class="bar-fill ${fill}" style="height:${Math.max(v>0?4:0,v/max*100)}%"></div></div><span class="bar-label">${escapeChartText(r.period)}</span></div>`}).join("")}</div>`;
}
function staffSummary(rows){if(!rows.length)return `<div class="card muted">No staff accounts found.</div>`;return `<div class="tablebox"><table><tr><th>Staff member</th><th>Records</th><th>Waste (kg)</th><th>Recycled (kg)</th><th>Carbon (kg CO₂e)</th></tr>${rows.map(r=>`<tr><td>${escapeHTML(r.name)}</td><td>${n(r.records)}</td><td>${n(r.waste_kg)}</td><td>${n(r.recycled_kg)}</td><td>${n(r.carbon_kg)}</td></tr>`).join("")}</table></div>`}
function metric(a,b){return `<div class="card"><div class="label">${a}</div><div class="value">${b}</div><div class="muted">${user.role==="admin"?"Across all user records":"Based on your records"}</div></div>`}
function chartEmpty(){return `<div class="chart-empty">No waste records yet. Add records to see this chart.</div>`}
function barChartByDate(rows,field){
  if(!rows.length)return chartEmpty();
  const grouped={};
  rows.forEach(r=>{const key=r.record_date;const value=field==="carbon"?(Number(r.quantity_kg)||0)*(Number(r.emission_factor)||0):(Number(r[field])||0);grouped[key]=(grouped[key]||0)+value;});
  const items=Object.entries(grouped).sort((a,b)=>a[0].localeCompare(b[0])).slice(-7);
  const max=Math.max(...items.map(x=>x[1]),1);
  return `<div class="bar-chart">${items.map(([day,value])=>`<div class="bar-column"><span class="bar-value">${n(value)}</span><div class="bar-track"><div class="bar-fill ${field==="carbon"?"carbon-fill":"waste-fill"}" style="height:${Math.max(value>0?4:0,value/max*100)}%"></div></div><span class="bar-label">${escapeChartText(day.slice(5))}</span></div>`).join("")}</div>`;
}

function metricWithDate(title, value) {
    const today = new Date().toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "long",
        year: "numeric"
    });

    return `
        <div class="card">
            <div class="label">${title}</div>
            <div class="value">${value}</div>
            <div class="muted">Date: ${today}</div>
        </div>
    `;
}
function categoryDonut(rows){
  if(!rows.length)return chartEmpty();
  const totals={};rows.forEach(r=>{const key=String(r.waste_type||"Other");totals[key]=(totals[key]||0)+(Number(r.quantity_kg)||0)});
  const entries=Object.entries(totals).sort((a,b)=>b[1]-a[1]);const total=entries.reduce((a,x)=>a+x[1],0);if(!total)return chartEmpty();
  const colors=["#168b64","#f0a33a","#4788c7","#9a72c7","#e06b63","#55aeb0","#89958e","#c17c4a"];
  let cursor=0;const stops=entries.map(([name,value],i)=>{const start=cursor;cursor+=value/total*100;return `${colors[i%colors.length]} ${start.toFixed(2)}% ${cursor.toFixed(2)}%`}).join(",");
  return `<div class="donut-layout"><div class="donut" style="background:conic-gradient(${stops})"><div class="donut-hole"><b>${n(total)}</b><span>kg total</span></div></div><div class="chart-legend">${entries.map(([name,value],i)=>`<div class="legend-row"><span class="legend-dot" style="background:${colors[i%colors.length]}"></span><span class="legend-name">${escapeChartText(name)}</span><b>${n(value)} kg</b></div>`).join("")}</div></div>`;
}
function recyclingDonut(rows){
  if(!rows.length)return chartEmpty();
  const total=rows.reduce((a,r)=>a+(Number(r.quantity_kg)||0),0);const recycled=rows.reduce((a,r)=>a+(Number(r.recycled_kg)||0),0);const remaining=Math.max(0,total-recycled);const rate=total?recycled/total*100:0;
  return `<div class="donut-layout"><div class="donut recycling-donut" style="background:conic-gradient(#168b64 0% ${rate}%,#e7eee9 ${rate}% 100%)"><div class="donut-hole"><b>${rate.toFixed(1)}%</b><span>recycled</span></div></div><div class="chart-legend"><div class="legend-row"><span class="legend-dot" style="background:#168b64"></span><span class="legend-name">Recycled</span><b>${n(recycled)} kg</b></div><div class="legend-row"><span class="legend-dot" style="background:#e7eee9"></span><span class="legend-name">Not recycled</span><b>${n(remaining)} kg</b></div><div class="legend-row legend-total"><span class="legend-name">Total waste</span><b>${n(total)} kg</b></div></div></div>`;
}
function escapeChartText(value){return String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));}
function render(t,h){$("#title").textContent=t;$("#content").innerHTML=h}
async function get(){records=await api("/api/waste")}
function form(){return `<div class="card"><h3>Add waste record</h3><p class="muted">Enter the waste category, total quantity, location and date. A trained Machine Learning model predicts the recycled quantity automatically.</p><form id="wform"><div class="formgrid"><div><label>Waste category</label><select id="type" required><option value="">Select category</option><option>Food</option><option>Plastic</option><option>Paper</option><option>Metal</option><option>Glass</option><option>E-waste</option><option>Other</option></select></div><div><label>Waste quantity (kg)</label><input id="qty" type="number" min=".01" step=".01" required placeholder="Enter quantity"></div><div><label>Location / department</label><input id="loc" list="locList" required placeholder="Canteen"><datalist id="locList"><option>Canteen</option><option>Classroom</option><option>Garden</option><option>Hostel</option><option>Laboratory</option><option>Library</option><option>Campus</option></datalist></div><div><label>Date</label><input id="dt" type="date" required value="${(d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0"))(new Date())}"></div></div><div class="notice">Automatically predicted: recycled quantity (kg). The prediction is based on historical category, quantity, date and location patterns.</div><button class="primary">Save waste record</button><span id="msg" class="muted"></span></form></div>`}
function table(){return `<div class="tablebox"><table><tr>${user.role==="admin"?"<th>Staff member</th>":""}<th>Date</th><th>Waste</th><th>Quantity</th><th>Recycled</th><th>Location</th><th>Carbon kg</th><th>Action</th></tr>${records.map(r=>`<tr>${user.role==="admin"?`<td>${escapeHTML(r.staff_name||"")}</td>`:""}<td>${r.record_date}</td><td>${escapeHTML(r.waste_type)}</td><td>${n(r.quantity_kg)}</td><td>${n(r.recycled_kg)}</td><td>${escapeHTML(r.location)}</td><td>${n(r.quantity_kg*r.emission_factor)}</td><td><button class="danger del" data-id="${r.id}">Delete</button></td></tr>`).join("")||`<tr><td colspan="${user.role==="admin"?8:7}" class="empty">No records yet. Add your first record above.</td></tr>`}</table></div>`}
async function save(e){e.preventDefault();try{const result=await api("/api/waste",{method:"POST",body:JSON.stringify({waste_type:$("#type").value,quantity_kg:$("#qty").value,location:$("#loc").value,record_date:$("#dt").value})});alert(result.message+"\nPredicted recycled: "+result.predicted_recycled_kg+" kg\nRemaining waste: "+result.remaining_waste_kg+" kg\nRecycling rate: "+result.recycling_rate_percent+"%\nEstimated carbon: "+result.carbon_emission_kg+" kg CO₂e");page("waste")}catch(x){$("#msg").textContent=x.message}}
function bindDel(){document.querySelectorAll(".del").forEach(b=>b.onclick=async()=>{if(confirm("Delete this record?")){await api("/api/waste/"+b.dataset.id,{method:"DELETE"});page("waste")}})}
async function analysis(){let el=$("#result");try{let d=await api("/api/ml/analyze",{method:"POST"});el.innerHTML=`<div class="cards" style="margin-top:18px">${metric("Next-day waste prediction",n(d.waste_prediction.next_day_waste_kg)+" kg")}${metric("Carbon prediction",n(d.carbon_prediction.predicted_carbon_kg)+" kg CO₂e")}${metric("Detected anomalies",d.anomaly_detection.anomaly_count)}</div><p class="muted">${d.waste_prediction.algorithm}; ${d.carbon_prediction.algorithm}; ${d.anomaly_detection.algorithm}. Results are generated using the saved trained models.</p><h3 class="section">Anomaly results</h3><div class="tablebox"><table><tr><th>Date</th><th>Category</th><th>Quantity (kg)</th><th>Model status</th></tr>${d.anomaly_detection.records.map(r=>`<tr><td>${r.date}</td><td>${escapeHTML(r.waste_type)}</td><td>${n(r.quantity_kg)}</td><td>${r.status}</td></tr>`).join("")}</table></div>`}catch(e){el.innerHTML=`<div class="notice">${e.message}</div>`}}
async function csv(){let d=await api("/api/export"),keys=user.role==="admin"?["staff_name","waste_type","quantity_kg","recycled_kg","location","record_date","emission_factor"]:["waste_type","quantity_kg","recycled_kg","location","record_date","emission_factor"],s=[keys.join(","),...d.map(r=>keys.map(k=>'"'+String(r[k]??"").replaceAll('"','""')+'"').join(","))].join("\n"),a=document.createElement("a");a.href=URL.createObjectURL(new Blob([s],{type:"text/csv"}));a.download="smartwastecarbon-report.csv";a.click()}
show();
