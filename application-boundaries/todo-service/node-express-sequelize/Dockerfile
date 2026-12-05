ARG PORT=3000

FROM node:24-alpine AS node

# Builder stage
FROM node AS builder

# Set node environment to production
ENV NODE_ENV production

#Use /app as the CWD
WORKDIR /app

# Copy package.json and package-lock.json to /app
COPY package*.json ./

# Install the libraries as user node
RUN npm ci --omit=dev

# Copy the rest of the code
COPY . .

# Open desired port (ARG declared before FROM is not visible inside a stage)
ARG PORT
EXPOSE ${PORT}

# Run development server
ENTRYPOINT ["npm", "start"]
