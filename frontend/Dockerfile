# Multi-stage build: compile the React app, then serve the static output
# with nginx. This is deliberately lighter than the old Streamlit image —
# no Python interpreter or heavy runtime deps in the final image, and no
# libgomp1-class native-library surprises, since nginx serves plain
# static files.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install
COPY . .
# VITE_* vars are baked in at build time (Vite convention) — pass them as
# build args from docker-compose if they differ from the defaults below.
ARG VITE_API_URL=http://localhost:8000
ARG VITE_API_KEY=
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_API_KEY=$VITE_API_KEY
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
