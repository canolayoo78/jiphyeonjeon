/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.fasterxml.jackson.annotation.JsonIgnore
 *  com.fasterxml.jackson.annotation.JsonProperty
 *  com.fasterxml.jackson.annotation.JsonProperty$Access
 *  javax.persistence.Column
 *  javax.persistence.Entity
 */
package com.ssafy.db.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.db.entity.BaseEntity;
import javax.persistence.Column;
import javax.persistence.Entity;

@Entity
public class User
extends BaseEntity {
    @Column(length=30)
    String position;
    @Column(length=30)
    String department;
    @Column(nullable=false, length=30)
    String name;
    @Column(nullable=false, unique=true, length=16)
    String userId;
    @JsonIgnore
    @JsonProperty(access=JsonProperty.Access.WRITE_ONLY)
    @Column(nullable=false, length=100)
    String password;

    public String getPosition() {
        return this.position;
    }

    public String getDepartment() {
        return this.department;
    }

    public String getName() {
        return this.name;
    }

    public String getUserId() {
        return this.userId;
    }

    public String getPassword() {
        return this.password;
    }

    public void setPosition(String position) {
        this.position = position;
    }

    public void setDepartment(String department) {
        this.department = department;
    }

    public void setName(String name) {
        this.name = name;
    }

    public void setUserId(String userId) {
        this.userId = userId;
    }

    @JsonIgnore
    @JsonProperty(access=JsonProperty.Access.WRITE_ONLY)
    public void setPassword(String password) {
        this.password = password;
    }
}

